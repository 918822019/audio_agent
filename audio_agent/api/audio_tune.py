from fastapi import APIRouter, UploadFile, File, Form
from audio_agent.analysis import fft, dynamics
from typing import Any, Callable, cast
import numpy as np
import logging
import uuid
import urllib.request
import urllib.error

# =========================================================
# tune_audio 函数加载策略说明
# =========================================================
# 设计目标：尽量在启动期避免硬失败。
# 1) 优先从 audio_agent.decision.engine 直接导入 tune_audio；
# 2) 若导入异常（例如依赖链未就绪），回退到动态 getattr；
# 3) 若最终不可用，direct fallback 会走本模块的简单增益兜底。
try:
    # 首选：直接导入（类型更明确，运行时也更快）
    from audio_agent.decision.engine import tune_audio as _imported_tune_audio

    tune_audio_fn: Callable[[np.ndarray, int], np.ndarray] | None = _imported_tune_audio
except Exception:
    # 兜底：模块可导入但符号可能尚未准备好时，使用 getattr 软获取
    from audio_agent.decision import engine

    tune_audio_fn = cast(
        Callable[[np.ndarray, int], np.ndarray] | None,
        getattr(engine, "tune_audio", None),
    )

import tempfile
import os

# =========================================================
# 事件模块可选依赖
# =========================================================
# 如果 events 模块不可用，不阻断主流程，只是失去 WS/事件通知能力。
try:
    from audio_agent.api import events as api_events
except Exception:
    # 明确将不可用状态记为 None，后续通过 if api_events is None 跳过上报
    api_events = None  # type: ignore[assignment]

# soundfile 可选：可用时优先写 float WAV（保真度更好）
try:
    import soundfile as sf  # type: ignore[import-untyped]
except Exception:
    sf = None

# scipy wavfile 作为兜底输出实现（int16）
from scipy.io import wavfile  # type: ignore[import-untyped]
import base64

from audio_agent.api.tune.contracts import STYLE_TARGET_CENTER_DB
from audio_agent.api.tune import profile_optimizer as profile_opt
from audio_agent.api.tune import llm_adapter
from audio_agent.api.tune import orchestrator
from audio_agent.api.tune import prompt_parser
from audio_agent.api.tune.tools import AGENT_TOOLS, execute_tool

# =========================================================
# 依赖注入说明
# =========================================================
# 将 urllib 模块显式挂给 llm_adapter，便于：
# 1) 统一网络实现来源
# 2) 测试中 monkeypatch llm_adapter.urllib.request.urlopen
# 说明：这里是“模块级注入”，让 llm_adapter 内部请求行为可统一替换。
llm_adapter.urllib = urllib  # type: ignore[attr-defined]

# 路由与日志器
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
    统一事件上报封装（best-effort）。

    行为：
      - 若 api_events 不可用，直接跳过；
      - 若 notify 抛异常，吞掉异常，不影响接口返回。

    参数：
      event_type: 事件类型，如 upload_tune_started/step/completed
      request_id/trace_id: 链路标识
      payload: 业务内容
      source: 事件来源（默认 api.audio_tune）
    """
    # 事件子系统不存在时，不做任何事（主流程优先）
    if api_events is None:
        return
    try:
        # 统一消息结构，便于消费端做通用解析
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
        # 事件发送失败不应影响调音 API 的同步返回
        pass


def _err(code: str, message: str, *, request_id: str | None = None, trace_id: str | None = None, **extra: Any) -> dict:
    """
    构造统一错误响应体（稳定契约）。

    结构：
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
    # 链路字段按需附加，避免空值污染返回体
    if request_id is not None:
        body["request_id"] = str(request_id)
    if trace_id is not None:
        body["trace_id"] = str(trace_id)
    # extra 可透传扩展字段（例如 debug 信息）
    if extra:
        body.update(extra)
    return body


def _parse_bool_form(value: Any, default: bool = True) -> bool:
    """
    解析 Form 字段中的布尔值。

    支持：
      True 语义: 1/true/yes/on
      False语义: 0/false/no/off
    其他值：回退 default
    """
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    # 无法识别时回退默认值，避免抛错影响主流程
    return default


def _style_from_prompt(prompt: str) -> dict[str, Any]:
    """
    非 LLM 路径的 prompt 风格解析（关键词规则）。

    实际实现委托给 prompt_parser.style_from_prompt。
    """
    return prompt_parser.style_from_prompt(prompt)


def _llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """
    LLM 路径的 prompt 解析。

    说明：
      - 使用 llm_adapter.llm_parse_prompt；
      - 注入 STYLE_TARGET_CENTER_DB 便于风格合法性约束；
      - 注入 style_fallback_fn 便于 LLM 异常时关键词回退。
    """
    return llm_adapter.llm_parse_prompt(
        prompt,
        style_target_center_db=STYLE_TARGET_CENTER_DB,
        style_fallback_fn=_style_from_prompt,
        api_key_override=api_key_override,
    )


def _safe_float(value: Any) -> float | None:
    """
    安全转换为 finite float。

    返回：
      - 有效浮点 -> float
      - 非法/NaN/Inf -> None
    """
    try:
        val = float(value)
    except Exception:
        return None
    if not np.isfinite(val):
        return None
    return val


def _default_agent_profile() -> dict[str, float]:
    """返回默认调音 profile。"""
    return profile_opt.default_agent_profile()


def _apply_agent_profile(
    audio: np.ndarray,
    profile: dict[str, float],
) -> np.ndarray:
    """将 profile 应用于音频（委托给 profile_optimizer）。"""
    return profile_opt.apply_agent_profile(audio, profile)


def _extract_audio_features(
    audio: np.ndarray,
    samplerate: int,
) -> dict[str, Any]:
    """
    从音频中提取决策特征。

    当前输出字段：
      - avg_rms_db
      - peak_db
      - dynamic_span_db
      - bands（频带能量字典）

    实现细节：
      - band_levels_db 优先尝试 dynamics 模块（若存在）
      - 若无则回退到 analysis.metrics.band_levels_db
      - 所有数值经 _safe_float 规整，避免 NaN/Inf 泄露到响应
    """
    # 1) 提取整体响度和峰值
    avg_rms_db = _safe_float(dynamics.rms_db(audio))
    peak_db = _safe_float(dynamics.peak_db(audio))

    # 2) 频段能量：先尝试 dynamics（可能由运行环境注入扩展）
    bands = {}
    try:
        bands = dynamics.band_levels_db(  # type: ignore[attr-defined]
            audio,
            samplerate=samplerate,
        )
    except Exception:
        # 3) 回退到 analysis.metrics 的稳定实现
        try:
            from audio_agent.analysis.metrics import band_levels_db

            bands = band_levels_db(audio, samplerate=samplerate)
        except Exception:
            bands = {}

    # 4) bands 值统一做 safe float，避免异常值进入下游
    normalized_bands = {}
    if isinstance(bands, dict):
        for key, value in bands.items():
            normalized_bands[str(key)] = _safe_float(value)

    # 5) 动态范围近似：peak - rms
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
    对当前调音结果进行单步评估。

    判定逻辑（按响度误差）：
      - |error_db| <= 1.0  -> good
      - |error_db| <= 4.0  -> warn
      - else               -> bad

    返回：
      {
        "fit": "good|warn|bad",
        "message": "...",
        "error_db": float|None
      }
    """
    rms_db = features.get("avg_rms_db")
    if rms_db is None:
        return {
            "fit": "bad",
            "message": "未能提取有效响度特征",
            "error_db": None,
        }

    # error 定义为“目标 - 当前”，正值表示当前偏小、需要增益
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
    """数值法 profile 单步更新。"""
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
    LLM 单步调参封装。

    注入内容：
      - agent_tools 定义（AGENT_TOOLS）
      - execute_tool_fn（执行工具）
      - numeric_step_fn（失败时数值兜底）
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
    将音频写入 WAV 文件（统一输出链路）。

    处理流程：
      1) 转 float64 并 clip 到 [-1, 1]
      2) 若 soundfile 可用：直接写 float wav
      3) 否则：转 int16 后用 scipy.io.wavfile 写

    这样可兼容不同部署环境，同时保证输出可播放。
    """
    # 统一数据类型，避免下游 writer 出现 dtype 分支行为
    data = np.asarray(audio, dtype=np.float64)
    # 写文件前做硬限幅，防止出界导致失真/报错
    data = np.clip(data, -1.0, 1.0)

    if sf is not None:
        # 优先走 soundfile：通常能直接写浮点 WAV
        sf.write(path, data, samplerate)
        return

    # 兜底路径：int16 PCM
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
    自动 A/B 评测：比较“调优前 vs 调优后”哪个更符合 prompt。

    流程：
      1) prompt 为空则直接跳过（返回 enabled=False）
      2) 将 before/after 写临时 wav -> base64
      3) 调用 llm_adapter.llm_ab_judge_audio_pair
      4) 输出结构化结果；失败时映射 error_code

    返回成功示例：
      {
        "enabled": True,
        "ok": True,
        "winner": "after",
        "confidence": 0.88,
        ...
      }

    返回失败示例：
      {
        "enabled": True,
        "ok": False,
        "error_code": "ab_judge_parse_failed",
        "message": "..."
      }
    """
    # 无 prompt 时不做主观评价：避免无目标比较
    if not str(prompt_text or "").strip():
        return {
            "enabled": False,
            "ok": False,
            "error_code": "ab_judge_prompt_empty",
            "message": "prompt 为空，跳过自动评价",
        }

    try:
        # 内部小工具：数组 -> 临时 wav -> base64
        def _wav_base64(arr: np.ndarray) -> str:
            # NamedTemporaryFile(delete=False) 便于跨平台（尤其 Windows）重复打开读取
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp:
                tmp_path = tmp.name
            try:
                _write_wav_file(tmp_path, np.asarray(arr, dtype=np.float64), int(samplerate))
                with open(tmp_path, "rb") as f:
                    return base64.b64encode(f.read()).decode("ascii")
            finally:
                # 无论成功失败都尽力清理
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
        # 将异常归一为稳定的 error_code，便于前端/监控处理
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
    上传音频并执行调优（主入口）。

    高层流程：
      A. 读取上传文件到临时路径并解析音频
      B. 统一 mode（当前 endpoint 以 agent 为主）
      C. 进入 agent 编排：
         - prompt 解析（LLM 或关键词）
         - orchestrator 迭代调优
         - 自动 A/B 评测（可选）
      D. 若 agent 异常，自动回退 direct 路径
      E. 输出 JSON（含 audio_base64）

    注意：
      - 响应以 JSON 为主，不直接流式返回音频；
      - audio_base64 为调优后 wav 数据，前端可自行下载/播放。
    """
    # 统一请求链路 ID：外部传入优先，未传则服务端生成
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)

    # 保留上传文件后缀，便于 process_audio_file 自动识别格式
    filename = file.filename or "upload.wav"
    suffix = os.path.splitext(filename)[-1]
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_in:
        # 读入上传流并落地临时文件
        tmp_in.write(file.file.read())
        tmp_in_path = tmp_in.name

    try:
        # 解析音频（返回 ndarray + samplerate）
        audio_data, samplerate = fft.process_audio_file(tmp_in_path)

        # =====================================================
        # mode 策略说明
        # =====================================================
        # 当前端点逻辑主路径是 agent；
        # direct 会被覆盖为 agent（若 agent 异常再内部 fallback 到 direct）。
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

        # 关键请求日志（便于排障）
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

        # =====================================================
        # Agent 主路径
        # =====================================================
        if resolved_mode == "agent":
            try:
                # 规范化文本参数
                prompt_text = str(prompt or "").strip()
                # use_llm 是 Form 字符串，需做布尔解析
                use_llm_flag = _parse_bool_form(use_llm, default=True)
                # API key 去掉首尾空白
                request_api_key = str(llm_api_key or "").strip()

                # prompt 解析策略：
                # - 有 prompt 且开启 use_llm -> LLM 解析
                # - 否则 -> 关键词解析
                parsed = (
                    _llm_parse_prompt(prompt_text, api_key_override=request_api_key)
                    if (prompt_text and use_llm_flag)
                    else _style_from_prompt(prompt_text)
                )

                # style 兜底到 natural_chat，避免空值导致下游异常
                style_id = str(parsed.get("style_id") or "natural_chat")
                # 从 style 映射目标响度中心，不存在时回退 -47dB
                target_center = float(STYLE_TARGET_CENTER_DB.get(style_id, -47.0))

                # 运行编排器（核心调优循环）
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

                # 解包编排结果（字段由 orchestrator 契约定义）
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

                # 自动 A/B 评测（可选）
                auto_judge = _auto_judge_tuned_audio(
                    prompt_text=prompt_text,
                    original_audio=np.asarray(audio_data, dtype=np.float64),
                    tuned_audio=np.asarray(applied, dtype=np.float64),
                    samplerate=int(samplerate),
                    request_api_key=request_api_key,
                )

                # 发送 A/B 完成事件（best-effort）
                _emit_tune_event(
                    event_type="ab_judge_completed",
                    request_id=req_id,
                    trace_id=trc_id,
                    payload=auto_judge,
                )

                # 输出调优后 wav 并编码 base64
                with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_out:
                    _write_wav_file(tmp_out.name, applied, samplerate)
                    tmp_out_path = tmp_out.name
                with open(tmp_out_path, "rb") as f:
                    result = f.read()
                # 成功路径清理输入与输出临时文件
                os.remove(tmp_in_path)
                os.remove(tmp_out_path)

                # profile 摘要（对外展示做 round，避免浮点噪声）
                tuning_profile = {
                    "gain_db": round(float(profile.get("gain_db", 0.0)), 2),
                    "eq_low_db": round(float(profile.get("eq_low_db", 0.0)), 2),
                    "eq_presence_db": round(float(profile.get("eq_presence_db", 0.0)), 2),
                    "compressor_ratio": round(float(profile.get("compressor_ratio", 2.0)), 2),
                    "compressor_threshold_db": round(float(profile.get("compressor_threshold_db", -18.0)), 2),
                }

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
                # agent 异常 -> 回退 direct
                logger.warning(
                    "audio_tune_agent_error request_id=%s fallback=direct file=%s error=%s",
                    req_id,
                    filename,
                    agent_exc,
                )
                resolved_mode = "direct"

        # =====================================================
        # direct 回退路径
        # =====================================================
        if resolved_mode == "direct":
            # 记录 agent 失败原因，回传给调用方便于定位
            fallback_error = str(locals().get("agent_exc", "unknown"))

            # 优先用外部 tune_audio；不可用则简单 +3dB 并防削波
            if tune_audio_fn is not None:
                applied = tune_audio_fn(audio_data, samplerate)
            else:
                gain = 10 ** (3.0 / 20.0)
                applied = np.asarray(audio_data, dtype=np.float64) * gain
                peak = float(np.max(np.abs(applied))) if applied.size else 0.0
                if peak > 0:
                    # 归一到 0.98，留一点 headroom
                    applied = applied / peak * 0.98

            # 统一输出 WAV -> base64
            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_out:
                _write_wav_file(tmp_out.name, applied, samplerate)
                tmp_out_path = tmp_out.name
            with open(tmp_out_path, "rb") as f:
                result = f.read()
            os.remove(tmp_in_path)
            os.remove(tmp_out_path)

            # direct 也返回特征，方便前端展示与日志比对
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
        # 顶层兜底：记录 exception + 尽力清理临时输入文件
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
