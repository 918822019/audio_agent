from fastapi import APIRouter, UploadFile, File, Form
from audio_agent.analysis import fft, dynamics
from typing import Any, Callable, cast
import numpy as np
import logging
import uuid
import urllib.request
import urllib.error

# 尝试优先从 decision.engine 直接导入 tune_audio
# 设计意图：
# 1) 运行时如果模块依赖完整，使用真实的调优函数；
# 2) 如果导入失败，降级到通过 getattr 动态获取，避免启动期硬失败。
try:
    from audio_agent.decision.engine import tune_audio as _imported_tune_audio

    tune_audio_fn: Callable[[np.ndarray, int], np.ndarray] | None = _imported_tune_audio
except Exception:
    from audio_agent.decision import engine

    tune_audio_fn = cast(
        Callable[[np.ndarray, int], np.ndarray] | None,
        getattr(engine, "tune_audio", None),
    )
import tempfile
import os

# 事件模块是可选依赖：若不存在，不影响主流程。
try:
    from audio_agent.api import events as api_events
except Exception:
    api_events = None  # type: ignore[assignment]

# soundfile 可选：存在时优先用于写 WAV（通常支持 float）。
try:
    import soundfile as sf  # type: ignore[import-untyped]
except Exception:
    sf = None

# 兜底 WAV 写入方案（int16）
from scipy.io import wavfile  # type: ignore[import-untyped]
import base64

from audio_agent.api.tune.contracts import STYLE_TARGET_CENTER_DB
from audio_agent.api.tune import profile_optimizer as profile_opt
from audio_agent.api.tune import llm_adapter
from audio_agent.api.tune import orchestrator
from audio_agent.api.tune import prompt_parser
from audio_agent.api.tune.tools import AGENT_TOOLS, execute_tool

# 将 urllib 注入 llm_adapter，便于其内部统一网络访问实现（可测试/可替换）。
llm_adapter.urllib = urllib  # type: ignore[attr-defined]

# 当前模块的路由与日志器
router = APIRouter()
logger = logging.getLogger("audio_agent.api.audio_tune")


def _emit_tune_event(
    *,
    event_type: str,
    request_id: str,
    trace_id: str,
    payload: dict[str, Any],
    source: str = "api.audio_tune",
) -> None:
    """
    统一事件上报封装。

    - 若事件模块不可用，直接返回；
    - 若事件上报失败，静默忽略，不阻断接口主流程。
    """
    if api_events is None:
        return
    try:
        api_events.notify(
            {
                "event_type": event_type,
                "request_id": request_id,
                "trace_id": trace_id,
                "source": source,
                "payload": payload,
            }
        )
    except Exception:
        pass


def _err(code: str, message: str, *, request_id: str | None = None, trace_id: str | None = None, **extra: Any) -> dict:
    """
    统一错误响应体结构，确保前端/调用方可稳定解析：
    {
      "ok": false,
      "error": {"code": "...", "message": "..."},
      "request_id": "...",
      "trace_id": "...",
      ...
    }
    """
    body: dict[str, Any] = {
        "ok": False,
        "error": {"code": str(code), "message": str(message)},
    }
    if request_id is not None:
        body["request_id"] = str(request_id)
    if trace_id is not None:
        body["trace_id"] = str(trace_id)
    if extra:
        body.update(extra)
    return body


def _parse_bool_form(value: Any, default: bool = True) -> bool:
    """
    表单布尔值解析：
    - 支持 1/true/yes/on => True
    - 支持 0/false/no/off => False
    - 其余非法值回退 default
    """
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def _style_from_prompt(prompt: str) -> dict[str, Any]:
    """
    非 LLM 的 prompt 风格解析路径（规则/关键词等）。
    """
    return prompt_parser.style_from_prompt(prompt)


def _llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """
    LLM 解析 prompt：
    - 结合 STYLE_TARGET_CENTER_DB 进行风格映射；
    - 若 LLM 失败，内部可回落到 style_fallback_fn。
    """
    return llm_adapter.llm_parse_prompt(
        prompt,
        style_target_center_db=STYLE_TARGET_CENTER_DB,
        style_fallback_fn=_style_from_prompt,
        api_key_override=api_key_override,
    )


def _safe_float(value: Any) -> float | None:
    """
    安全浮点转换：
    - 转换失败返回 None
    - NaN/Inf 返回 None
    """
    try:
        val = float(value)
    except Exception:
        return None
    if not np.isfinite(val):
        return None
    return val


def _default_agent_profile() -> dict[str, float]:
    """
    获取 agent 默认调音参数配置。
    """
    return profile_opt.default_agent_profile()


def _apply_agent_profile(
    audio: np.ndarray,
    profile: dict[str, float],
) -> np.ndarray:
    """
    将 profile 应用于音频，返回处理后的音频。
    """
    return profile_opt.apply_agent_profile(audio, profile)


def _extract_audio_features(
    audio: np.ndarray,
    samplerate: int,
) -> dict[str, Any]:
    """
    音频特征提取封装，输出结构尽量稳定：
    - avg_rms_db: 平均响度（RMS dB）
    - peak_db: 峰值电平（dB）
    - dynamic_span_db: 峰值与 RMS 的差值（动态跨度）
    - bands: 分频段能量（dB）
    """
    avg_rms_db = _safe_float(dynamics.rms_db(audio))
    peak_db = _safe_float(dynamics.peak_db(audio))

    bands = {}
    try:
        # 优先使用 dynamics 下的实现（若存在）
        bands = dynamics.band_levels_db(  # type: ignore[attr-defined]
            audio,
            samplerate=samplerate,
        )
    except Exception:
        try:
            # 兜底到 metrics 模块
            from audio_agent.analysis.metrics import band_levels_db

            bands = band_levels_db(audio, samplerate=samplerate)
        except Exception:
            bands = {}

    # 标准化 band 输出：key 统一字符串，value 统一安全浮点或 None
    normalized_bands = {}
    if isinstance(bands, dict):
        for key, value in bands.items():
            normalized_bands[str(key)] = _safe_float(value)

    dynamic_span = None
    if peak_db is not None and avg_rms_db is not None:
        dynamic_span = _safe_float(float(peak_db) - float(avg_rms_db))

    return {
        "avg_rms_db": avg_rms_db,
        "peak_db": peak_db,
        "dynamic_span_db": dynamic_span,
        "bands": normalized_bands,
    }


def _evaluate_agent_step(
    features: dict[str, Any],
    target_center_db: float,
) -> dict[str, Any]:
    """
    对当前一步调优效果做打分：
    - 以 avg_rms_db 与 target_center_db 的误差为核心指标；
    - |误差| <= 1dB => good
    - |误差| <= 4dB => warn
    - 其余 => bad
    """
    rms_db = features.get("avg_rms_db")
    if rms_db is None:
        return {
            "fit": "bad",
            "message": "未能提取有效响度特征",
            "error_db": None,
        }

    err = float(target_center_db) - float(rms_db)
    abs_err = abs(err)
    fit = "good" if abs_err <= 1.0 else ("warn" if abs_err <= 4.0 else "bad")
    return {
        "fit": fit,
        "message": f"当前响度偏差 {err:.2f} dB",
        "error_db": round(err, 3),
    }


def _step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
) -> dict[str, float]:
    """
    数值法 profile 单步更新（非 LLM）。
    """
    return profile_opt.step_agent_profile(profile, features, target_center_db)


def _llm_step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    style_id: str,
    history: list[dict[str, Any]],
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """
    LLM+工具链的 profile 单步更新：
    - 提供 AGENT_TOOLS 与 execute_tool；
    - 当 LLM 输出不可用时，允许 numeric_step_fn 兜底。
    """
    return llm_adapter.llm_step_agent_profile(
        profile=profile,
        features=features,
        target_center_db=target_center_db,
        style_id=style_id,
        history=history,
        agent_tools=AGENT_TOOLS,
        execute_tool_fn=execute_tool,
        numeric_step_fn=_step_agent_profile,
        api_key_override=api_key_override,
    )


def _write_wav_file(path: str, audio: np.ndarray, samplerate: int) -> None:
    """
    将音频写入 WAV：
    1) 统一为 float64 并裁剪到 [-1, 1]
    2) 若 soundfile 可用，直接写浮点 WAV
    3) 否则转 int16，用 scipy.io.wavfile 写入
    """
    data = np.asarray(audio, dtype=np.float64)
    data = np.clip(data, -1.0, 1.0)

    if sf is not None:
        sf.write(path, data, samplerate)
        return

    int16_data = (data * 32767.0).astype(np.int16)
    wavfile.write(path, samplerate, int16_data)


def _auto_judge_tuned_audio(
    *,
    prompt_text: str,
    original_audio: np.ndarray,
    tuned_audio: np.ndarray,
    samplerate: int,
    request_api_key: str,
) -> dict[str, Any]:
    """
    自动 A/B 评价（LLM）：
    - 将原始与调优后音频编码为 WAV base64；
    - 调用 llm_ab_judge_audio_pair 进行主观偏好判断；
    - 返回统一结构，失败时按错误前缀归类 error_code。
    """
    if not str(prompt_text or "").strip():
        return {
            "enabled": False,
            "ok": False,
            "error_code": "ab_judge_prompt_empty",
            "message": "prompt 为空，跳过自动评价",
        }

    try:
        # 内部工具：把 numpy 音频临时写成 wav，再读出为 base64
        def _wav_base64(arr: np.ndarray) -> str:
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                tmp_path = tmp.name
            try:
                _write_wav_file(tmp_path, np.asarray(arr, dtype=np.float64), int(samplerate))
                with open(tmp_path, "rb") as f:
                    return base64.b64encode(f.read()).decode("ascii")
            finally:
                try:
                    os.remove(tmp_path)
                except Exception:
                    pass

        before_b64 = _wav_base64(original_audio)
        after_b64 = _wav_base64(tuned_audio)

        judged = llm_adapter.llm_ab_judge_audio_pair(
            prompt=prompt_text,
            before_audio_base64=before_b64,
            after_audio_base64=after_b64,
            mime_type="audio/wav",
            api_key_override=request_api_key or None,
        )
        return {
            "enabled": True,
            "ok": True,
            "winner": judged.get("winner"),
            "confidence": judged.get("confidence"),
            "reason": judged.get("reason"),
            "scores": judged.get("scores"),
            "elapsed_ms": judged.get("elapsed_ms"),
            "model": judged.get("model"),
            "api_url": judged.get("api_url"),
        }
    except Exception as e:
        # 通过错误消息前缀做细分，便于前端和日志快速定位问题类型
        msg = str(e)
        if msg.startswith("ab_judge_missing_api_key"):
            code = "ab_judge_missing_api_key"
        elif msg.startswith("ab_judge_http_error"):
            code = "ab_judge_http_error"
        elif msg.startswith("ab_judge_network_error"):
            code = "ab_judge_network_error"
        elif msg.startswith("ab_judge_parse_failed"):
            code = "ab_judge_parse_failed"
        else:
            code = "ab_judge_failed"
        return {
            "enabled": True,
            "ok": False,
            "error_code": code,
            "message": msg,
        }


@router.post("/audio/tune", summary="上传音频并调优，返回调优后音频")
def audio_tune_endpoint(
    file: UploadFile = File(...),
    mode: str = Form("agent"),
    max_steps: int = Form(5),
    min_step_ms: int = Form(120),
    prompt: str = Form(""),
    use_llm: str = Form("true"),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    """
    音频调优 API 主入口。

    整体流程：
    1) 接收上传文件并写入临时文件；
    2) 解析音频；
    3) 优先走 agent 编排调优（LLM + 数值兜底）；
    4) agent 异常时自动回退 direct 模式；
    5) 返回调优后音频（base64）及过程信息。
    """
    # 请求标识：若调用方没传，自动生成并让 trace_id 跟随 request_id
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)

    # 保留原始后缀，便于 process_audio_file 兼容不同输入格式
    filename = file.filename or "upload.wav"
    suffix = os.path.splitext(filename)[-1]
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_in:
        tmp_in.write(file.file.read())
        tmp_in_path = tmp_in.name

    try:
        # 解析输入音频为 numpy 与采样率
        audio_data, samplerate = fft.process_audio_file(tmp_in_path)

        # mode 解析策略：
        # 当前 endpoint 逻辑上仅支持 agent，其他 mode 会被覆盖或警告后回落 agent。
        requested_mode = str(mode or "").strip().lower()
        resolved_mode = "agent"
        if requested_mode in {"direct"}:
            logger.warning(
                "audio_tune_mode_overridden requested=direct resolved=agent reason=endpoint_agent_only",
            )
        elif requested_mode in {"", "agent", "auto", "1", "true"}:
            resolved_mode = "agent"
        else:
            logger.warning(
                "audio_tune_unknown_mode requested=%s fallback=agent",
                requested_mode,
            )

        # 请求级日志，方便线上排查输入规模和参数分流
        logger.info(
            "audio_tune_request request_id=%s trace_id=%s requested_mode=%s resolved_mode=%s file=%s samplerate=%s samples=%s",
            req_id,
            trc_id,
            requested_mode,
            resolved_mode,
            filename,
            samplerate,
            int(np.asarray(audio_data).size),
        )

        # --- Agent 主路径 ---
        if resolved_mode == "agent":
            try:
                prompt_text = str(prompt or "").strip()
                use_llm_flag = _parse_bool_form(use_llm, default=True)
                request_api_key = str(llm_api_key or "").strip()

                # prompt 解析：有 prompt 且允许 LLM => 走 LLM；否则规则解析
                parsed = (
                    _llm_parse_prompt(prompt_text, api_key_override=request_api_key)
                    if (prompt_text and use_llm_flag)
                    else _style_from_prompt(prompt_text)
                )

                # 风格映射目标中心响度（未知风格给默认值）
                style_id = str(parsed.get("style_id") or "natural_chat")
                target_center = float(STYLE_TARGET_CENTER_DB.get(style_id, -47.0))

                # 调 orchestrator 执行多步调优
                run_result = orchestrator.run_agent_tuning(
                    audio_data=np.asarray(audio_data, dtype=np.float64),
                    samplerate=int(samplerate),
                    style_id=style_id,
                    target_center=target_center,
                    max_steps=int(max_steps),
                    min_step_ms=int(min_step_ms),
                    use_llm=use_llm_flag,
                    request_api_key=request_api_key,
                    request_id=req_id,
                    trace_id=trc_id,
                    filename=filename,
                    apply_profile_fn=_apply_agent_profile,
                    extract_features_fn=_extract_audio_features,
                    evaluate_step_fn=_evaluate_agent_step,
                    numeric_step_fn=_step_agent_profile,
                    llm_step_fn=_llm_step_agent_profile,
                    default_profile_fn=_default_agent_profile,
                    emit_event_fn=_emit_tune_event,
                )

                # 解包 orchestrator 结果
                applied = run_result["applied_audio"]
                profile = run_result["profile"]
                history = run_result["history"]
                actions = run_result["actions"]
                final_features = run_result["final_features"]
                final_evaluation = run_result["final_evaluation"]
                best_score = run_result.get("best_score")
                best_step = run_result.get("best_step")
                stop_reason = run_result.get("stop_reason")
                steps = run_result["steps"]
                step_min_ms = run_result["step_min_ms"]
                total_elapsed_ms = run_result["total_elapsed_ms"]
                agent_debug = run_result.get("agent_debug", {})

                # 可选：自动 A/B 评价（取决于 prompt 和 API key 等条件）
                auto_judge = _auto_judge_tuned_audio(
                    prompt_text=prompt_text,
                    original_audio=np.asarray(audio_data, dtype=np.float64),
                    tuned_audio=np.asarray(applied, dtype=np.float64),
                    samplerate=int(samplerate),
                    request_api_key=request_api_key,
                )

                _emit_tune_event(
                    event_type="ab_judge_completed",
                    request_id=req_id,
                    trace_id=trc_id,
                    payload=auto_judge,
                )

                # 输出调优后音频为 WAV 并回传 base64
                with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_out:
                    _write_wav_file(tmp_out.name, applied, samplerate)
                    tmp_out_path = tmp_out.name
                with open(tmp_out_path, "rb") as f:
                    result = f.read()
                os.remove(tmp_in_path)
                os.remove(tmp_out_path)

                # 前端友好的 profile 摘要（保留关键参数并四舍五入）
                tuning_profile = {
                    "gain_db": round(float(profile.get("gain_db", 0.0)), 2),
                    "eq_low_db": round(float(profile.get("eq_low_db", 0.0)), 2),
                    "eq_presence_db": round(float(profile.get("eq_presence_db", 0.0)), 2),
                    "compressor_ratio": round(float(profile.get("compressor_ratio", 2.0)), 2),
                    "compressor_threshold_db": round(float(profile.get("compressor_threshold_db", -18.0)), 2),
                }

                # Agent 成功响应
                return {
                    "ok": True,
                    "request_id": req_id,
                    "trace_id": trc_id,
                    "mode": "agent",
                    "style_id": style_id,
                    "target_center_db": target_center,
                    "max_steps": steps,
                    "min_step_ms": step_min_ms,
                    "total_elapsed_ms": round(float(total_elapsed_ms), 2),
                    "best_score": round(float(best_score), 4) if isinstance(best_score, (int, float)) else None,
                    "best_step": int(best_step) if isinstance(best_step, int) else None,
                    "stop_reason": str(stop_reason) if isinstance(stop_reason, str) else None,
                    "agent_debug": {
                        "pipeline": "llm_plus_numeric_guarded",
                        "actual_steps": len(history),
                        "max_steps": steps,
                        "stop_reason": str(stop_reason) if isinstance(stop_reason, str) else None,
                        "total_elapsed_ms": round(float(total_elapsed_ms), 2),
                        "llm_invalid_count": int(agent_debug.get("llm_invalid_count", 0)) if isinstance(agent_debug, dict) else 0,
                        "forced_numeric_count": int(agent_debug.get("forced_numeric_count", 0)) if isinstance(agent_debug, dict) else 0,
                        "llm_cooldown_left": int(agent_debug.get("llm_cooldown_left", 0)) if isinstance(agent_debug, dict) else 0,
                    },
                    "prompt": {
                        "text": prompt_text,
                        "parsed_style_id": style_id,
                        "reason": parsed.get("reason"),
                        "confidence": parsed.get("confidence"),
                        "llm_trace": parsed.get("llm_trace") or [],
                    },
                    "request": {
                        "requested_mode": requested_mode,
                        "resolved_mode": resolved_mode,
                        "use_llm": use_llm_flag,
                        "request_api_key": bool(request_api_key),
                        "prompt_empty": (len(prompt_text) == 0),
                        "prompt_len": len(prompt_text),
                    },
                    "history": history,
                    "actions": actions,
                    "tuning_profile": tuning_profile,
                    "features": final_features,
                    "evaluation": final_evaluation,
                    "auto_judge": auto_judge,
                    "audio_base64": base64.b64encode(result).decode("ascii"),
                }
            except Exception as agent_exc:
                # agent 路径失败后自动回退 direct，保障接口尽量可用
                logger.warning(
                    "audio_tune_agent_error request_id=%s fallback=direct file=%s error=%s",
                    req_id,
                    filename,
                    agent_exc,
                )
                resolved_mode = "direct"

        # --- Direct 回退路径 ---
        if resolved_mode == "direct":
            fallback_error = str(locals().get("agent_exc", "unknown"))

            # 优先使用外部导入 tune_audio；若无则用简单增益+防削波处理
            if tune_audio_fn is not None:
                applied = tune_audio_fn(audio_data, samplerate)
            else:
                gain = 10 ** (3.0 / 20.0)
                applied = np.asarray(audio_data, dtype=np.float64) * gain
                peak = float(np.max(np.abs(applied))) if applied.size else 0.0
                if peak > 0:
                    applied = applied / peak * 0.98

            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_out:
                _write_wav_file(tmp_out.name, applied, samplerate)
                tmp_out_path = tmp_out.name
            with open(tmp_out_path, "rb") as f:
                result = f.read()
            os.remove(tmp_in_path)
            os.remove(tmp_out_path)

            # direct 仅给最终特征，不包含迭代 history
            direct_features = _extract_audio_features(applied, samplerate)
            _emit_tune_event(
                event_type="upload_tune_completed",
                request_id=req_id,
                trace_id=trc_id,
                payload={
                    "steps": 0,
                    "fit": "warn",
                    "fallback": True,
                    "fallback_reason": f"agent 异常，已回退到 direct 模式: {fallback_error}",
                },
            )
            return {
                "ok": True,
                "request_id": req_id,
                "trace_id": trc_id,
                "mode": "direct",
                "fallback": True,
                "fallback_reason": f"agent 异常，已回退到 direct 模式: {fallback_error}",
                "request": {
                    "requested_mode": requested_mode,
                    "resolved_mode": "direct",
                },
                "features": direct_features,
                "evaluation": {"fit": "warn", "message": "direct 模式无迭代"},
                "audio_base64": base64.b64encode(result).decode("ascii"),
            }

    except Exception as e:
        # 顶层兜底：记录完整堆栈，清理输入临时文件，返回统一错误结构
        logger.exception(
            "audio_tune_failed request_id=%s file=%s mode=%s error=%s",
            req_id,
            filename,
            resolved_mode if "resolved_mode" in locals() else mode,
            e,
        )
        try:
            os.remove(tmp_in_path)
        except Exception:
            pass
        return _err("audio_tune_failed", str(e), request_id=req_id, trace_id=trc_id)
