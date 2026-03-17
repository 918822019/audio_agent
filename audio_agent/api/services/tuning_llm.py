from __future__ import annotations

import io
import json
import os
import time
import wave
import urllib.error
import urllib.request
import logging
from contextlib import contextmanager
from typing import Any, Callable, cast

import numpy as np

from audio_agent.api import events as api_events
from audio_agent.api.tune import llm_adapter
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
)
from audio_agent.api.tune import profile_optimizer
from audio_agent.api.tune import tools as agent_tools_mod
from audio_agent.api.tune import orchestrator
from audio_agent.api.tune import response_builder


JsonDict = dict[str, Any]
"""
audio_agent.api.services.tuning_llm

用于音频调优的高阶服务辅助模块，负责：
- 请求解析与追踪
- 读取并解码上传的音频
- 调用 orchestrator/agent 执行调优循环
- 使用 LLM 解析风格提示
- 构建响应负载与 A/B 评判结果

本模块主要是薄包装层和适配器；实际的调优逻辑由 orchestrator
和 profile_optimizer 等模块完成。此处的文档字符串用于说明
主要函数的目的并帮助后续维护者理解模块间的数据流。
"""
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]

logger = logging.getLogger("audio_agent.api.services.tuning_llm")

SPAN_RUN_AUDIO_TUNE_ROOT = "tuning_llm.run_audio_tune"
SPAN_UPLOAD_READ = "upload.read"
SPAN_AUDIO_DECODE = "audio.decode"
SPAN_PROMPT_RESOLVE_STYLE = "prompt.resolve_style"
SPAN_ORCHESTRATOR_RUN = "orchestrator.run_agent_tuning"
SPAN_RESPONSE_BUILD = "response.build_agent_response"

SPAN_LLM_PARSE_ROOT = "tuning_llm.llm_parse_prompt"
SPAN_LLM_PARSE_HTTP = "llm_parse_prompt.http_call"
SPAN_LLM_PARSE_PARSE_RESPONSE = "llm_parse_prompt.parse_response"


def _current_trace_ids() -> tuple[str, str]:
    try:
        req_id, trc_id = api_events.get_trace_context()
        return str(req_id or "-"), str(trc_id or "-")
    except Exception:
        return "-", "-"


def _log_info(msg: str, *args: Any) -> None:
    req_id, trc_id = _current_trace_ids()
    logger.info(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def _log_warning(msg: str, *args: Any) -> None:
    req_id, trc_id = _current_trace_ids()
    logger.warning(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def _to_mono_float64(audio: np.ndarray) -> np.ndarray:
    """将音频数组转换为归一化的单声道 float64 数组。

    处理多通道音频（通过在通道维度上取平均），并将整数 PCM
    范围归一化到 [-1.0, 1.0]。确保返回数据的峰值振幅不超过 1.0。
    """
    arr = np.asarray(audio)
    if arr.ndim == 1:
        mono = arr
    else:
        mono = np.mean(arr, axis=1)

    if np.issubdtype(mono.dtype, np.integer):
        info = np.iinfo(mono.dtype)
        max_abs = float(max(abs(info.min), info.max))
        out = mono.astype(np.float64) / max_abs
    else:
        out = mono.astype(np.float64)

    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 1.0:
        out = out / peak
    return out


def _wav_bytes_from_float64(audio: np.ndarray, samplerate: int) -> bytes:
    """将 float64 单声道 PCM 数组编码为 WAV 字节（16-bit PCM）。

    输入会被裁剪到 [-1, 1]，缩放到 int16 并使用 wave 模块打包为标准
    的 WAV 容器格式后返回字节内容。
    """
    arr = np.asarray(audio, dtype=np.float64).reshape(-1)
    arr = np.clip(arr, -1.0, 1.0)
    pcm = (arr * 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(int(samplerate))
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def _extract_features(audio: np.ndarray, samplerate: int) -> dict[str, Any]:
    """从单声道 float 数组提取简单的响度/动态特征。

    返回包含 RMS（dB）、峰值（dB）以及动态范围（peak - rms）的字典，
    这些特征用于调优与评估逻辑判断与目标电平的匹配程度。
    """
    arr = np.asarray(audio, dtype=np.float64).reshape(-1)
    if arr.size == 0:
        return {
            "avg_rms_db": None,
            "peak_db": None,
            "dynamic_span_db": None,
            "bands": {},
        }

    rms = float(np.sqrt(np.mean(arr * arr)))
    peak = float(np.max(np.abs(arr)))

    def _db(v: float) -> float:
        return 20.0 * np.log10(max(v, 1e-12))

    rms_db = _db(rms)
    peak_db = _db(peak)
    dynamic_span_db = max(0.0, peak_db - rms_db)

    return {
        "avg_rms_db": round(float(rms_db), 3),
        "peak_db": round(float(peak_db), 3),
        "dynamic_span_db": round(float(dynamic_span_db), 3),
        "bands": {},
    }


def _evaluate_step(features: dict[str, Any], target_center: float) -> dict[str, Any]:
    """基于提取的特征评估单次调优步骤。

    将平均 RMS(dB) 与给定的 target_center 比较，返回包含匹配等级
    (fit)、误差（error_db）及目标值的评估字典。
    """
    rms_db = features.get("avg_rms_db")
    if not isinstance(rms_db, (int, float)):
        return {"fit": "warn", "error_db": None, "message": "missing_rms"}

    error_db = float(target_center) - float(rms_db)
    abs_err = abs(error_db)
    if abs_err <= 1.5:
        fit = "good"
    elif abs_err <= 4.0:
        fit = "ok"
    else:
        fit = "warn"
    return {
        "fit": fit,
        "error_db": round(float(error_db), 3),
        "target_center_db": float(target_center),
    }


def _emit_event_compat(event_type: str, request_id: str, trace_id: str, payload: dict[str, Any]) -> None:
    try:
        from audio_agent.api import events as api_events_local

        api_events_local.notify(
            {
                "event_type": event_type,
                "request_id": request_id,
                "trace_id": trace_id,
                "source": "api.tuning_llm",
                "payload": payload,
            }
        )
    except Exception:
        pass


def _read_upload_bytes(upload_file) -> bytes:
    """在同步处理场景下读取上传内容并返回原始字节。

    支持直接传入 bytes/bytearray，支持具有 .file 属性的文件包装器（如
    Starlette/FastAPI 的 UploadFile），也支持实现 .read() 方法的类。
    如果遇到不支持的类型或 .read() 返回一个 awaitable，则抛出 RuntimeError。
    """
    if isinstance(upload_file, (bytes, bytearray)):
        return bytes(upload_file)

    if hasattr(upload_file, "file") and upload_file.file is not None:
        try:
            upload_file.file.seek(0)
        except Exception:
            pass
        data = upload_file.file.read()
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)

    if hasattr(upload_file, "read"):
        data = upload_file.read()
        if hasattr(data, "__await__"):
            raise RuntimeError("upload_file.read() returned awaitable in sync context")
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)

    raise RuntimeError("unsupported upload_file type for sync read")


def _decode_audio_bytes(raw: bytes) -> tuple[np.ndarray, int]:
    """将原始音频字节解码为单声道 float64 numpy 数组与采样率。

    优先使用标准库的 wave 模块解码 16-bit WAV/PCM 数据；若失败且安装了
    soundfile，则回退使用 soundfile 支持更多格式。异常会被封装为
    明确的 RuntimeError，携带诊断信息。
    """
    try:
        with wave.open(io.BytesIO(raw), "rb") as wf:
            sr = int(wf.getframerate())
            ch = int(wf.getnchannels())
            sw = int(wf.getsampwidth())
            n = int(wf.getnframes())
            frames = wf.readframes(n)
        if sw != 2:
            raise RuntimeError("unsupported_wav_sampwidth")
        audio_i16 = np.frombuffer(frames, dtype=np.int16)
        if ch > 1:
            audio_i16 = audio_i16.reshape(-1, ch)
        return _to_mono_float64(audio_i16), sr
    except Exception:
        # Fall through to soundfile-based decoding
        pass

    try:
        import soundfile as sf  # type: ignore

        data, sr = sf.read(io.BytesIO(raw), always_2d=False)
        return _to_mono_float64(np.asarray(data)), int(sr)
    except Exception as e:
        # Normalize exceptions to a clear RuntimeError used by callers
        raise RuntimeError(f"audio_decode_failed:{e}")


def _trace_emit(
    *,
    request_id: str,
    trace_id: str,
    root_span: str,
    span: str,
    stage: str,
    status: str,
    kind: str = "internal",
    parent_span: str = "",
    elapsed_ms: float | None = None,
    fields: dict[str, Any] | None = None,
    io: dict[str, Any] | None = None,
) -> None:
    api_events.notify(
        api_events.build_trace_event(
            request_id=request_id,
            trace_id=trace_id,
            source="api.services.tuning_llm",
            span=span,
            parent_span=parent_span,
            stage=stage,
            status=status,
            kind=kind,
            elapsed_ms=elapsed_ms,
            fields=fields,
            io=io,
            trace={
                "root_span": root_span,
                "depth": 0 if not parent_span else 1,
                "component": "api.services.tuning_llm",
            },
        )
    )



@contextmanager
def _trace_span(
    *,
    request_id: str,
    trace_id: str,
    root_span: str,
    span: str,
    kind: str = "internal",
    parent_span: str = "",
    fields: dict[str, Any] | None = None,
    io_in: dict[str, Any] | None = None,
):
    started = time.perf_counter()
    _trace_emit(
        request_id=request_id,
        trace_id=trace_id,
        root_span=root_span,
        span=span,
        stage="start",
        status="ok",
        kind=kind,
        parent_span=parent_span,
        fields=fields or {},
        io={"in": api_events.summarize_for_trace(io_in or {})},
    )
    try:
        yield
        _trace_emit(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=span,
            stage="end",
            status="ok",
            kind=kind,
            parent_span=parent_span,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )
    except Exception as e:
        _trace_emit(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=span,
            stage="end",
            status="error",
            kind=kind,
            parent_span=parent_span,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            fields={"error": str(e)},
        )
        raise


def _build_error_out(*, request_id: str, trace_id: str, code: str, message: str) -> JsonDict:
    return {
        "ok": False,
        "request_id": request_id,
        "trace_id": trace_id,
        "error": {"code": str(code), "message": str(message)},
    }


def _resolve_style_and_target(*, prompt_text: str, llm_api_key: str) -> tuple[dict[str, Any], str, float]:
    parsed_prompt = llm_parse_prompt(prompt_text, api_key_override=(llm_api_key or None))
    style_id = str(parsed_prompt.get("style_id") or "natural_chat")
    target_center_map = {
        "natural_chat": -47.0,
        "clear_bright": -44.0,
        "warm_close": -40.0,
        "radio_host": -42.0,
    }
    target_center = target_center_map.get(style_id, -47.0)
    return parsed_prompt, style_id, float(target_center)


def _run_orchestrator(
    *,
    audio: np.ndarray,
    sr: int,
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    llm_enabled: bool,
    api_key_for_step: str,
    request_id: str,
    trace_id: str,
    filename: str,
) -> dict[str, Any]:
    """适配器：调用 orchestrator 的 agent 调优循环。

    通过注入具体的回调函数（特征提取、步骤评估、参数步进、以及 LLM
    驱动的步进器），使 orchestrator 保持与服务具体策略的解耦。
    """
    return orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=sr,
        style_id=style_id,
        target_center=float(target_center),
        max_steps=int(max_steps),
        min_step_ms=int(min_step_ms),
        use_llm=llm_enabled,
        request_api_key=api_key_for_step,
        request_id=request_id,
        trace_id=trace_id,
        filename=filename,
        apply_profile_fn=profile_optimizer.apply_agent_profile,
        extract_features_fn=_extract_features,
        evaluate_step_fn=_evaluate_step,
        numeric_step_fn=profile_optimizer.step_agent_profile,
        llm_step_fn=lambda **kwargs: llm_adapter.llm_step_agent_profile(
            profile=kwargs["profile"],
            features=kwargs["features"],
            target_center_db=kwargs["target_center_db"],
            style_id=kwargs["style_id"],
            history=kwargs["history"],
            agent_tools=agent_tools_mod.AGENT_TOOLS,
            execute_tool_fn=agent_tools_mod.execute_tool,
            numeric_step_fn=profile_optimizer.step_agent_profile,
            api_key_override=kwargs.get("api_key_override"),
        ),
        default_profile_fn=profile_optimizer.default_agent_profile,
        emit_event_fn=_emit_event_compat,
    )


def _build_agent_tune_success_out(
    *,
    result: dict[str, Any],
    sr: int,
    request_id: str,
    trace_id: str,
    requested_mode: str,
    resolved_mode: str,
    llm_enabled: bool,
    api_key_for_step: str,
    prompt_text: str,
    parsed_prompt: dict[str, Any],
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    total_elapsed: float,
) -> JsonDict:
    """构造 agent 调优成功时的外层 JSON 响应。

    将最终应用的音频编码为 WAV 字节，并委托 response_builder 构建
    完整的返回对象。
    """
    applied_audio = np.asarray(result.get("applied_audio"), dtype=np.float64)
    out_wav = _wav_bytes_from_float64(applied_audio, sr)

    out = response_builder.build_agent_response(
        request_id=request_id,
        trace_id=trace_id,
        requested_mode=requested_mode,
        resolved_mode=resolved_mode,
        use_llm=llm_enabled,
        request_api_key=api_key_for_step,
        prompt_text=prompt_text,
        parsed_prompt=parsed_prompt,
        style_id=style_id,
        target_center_db=float(target_center),
        steps=int(max_steps),
        step_min_ms=int(min_step_ms),
        total_elapsed_ms=float(total_elapsed),
        best_score=result.get("best_score"),
        best_step=result.get("best_step"),
        stop_reason=result.get("stop_reason"),
        agent_debug=result.get("agent_debug"),
        history=result.get("history") or [],
        actions=result.get("actions") or [],
        tuning_profile=result.get("profile") or {},
        features=result.get("final_features") or {},
        evaluation=result.get("final_evaluation") or {},
        auto_judge={},
        output_wav_bytes=out_wav,
    )
    out["mode_requested"] = requested_mode
    out["mode_resolved"] = resolved_mode
    return out


def run_audio_tune(
        *,
        upload_file,  # 上传的文件对象（通常是 MultiDict 中的文件流）
        mode: str,  # 运行模式，例如 "agent" 或 "manual"
        max_steps: int,  # 最大迭代步数
        min_step_ms: int,  # 每步处理的最小毫秒数（可能用于控制计算粒度）
        prompt: str,  # 用户输入的调优提示词（如 "让声音更清脆"）
        use_llm: str,  # 是否启用 LLM 的开关字符串 ("true"/"false")
        llm_api_key: str,  # LLM 调用的 API 密钥
        request_id: str,  # 请求唯一标识，用于链路追踪
        trace_id: str,  # 追踪 ID，用于跨服务日志关联
        logger,  # 日志记录器实例
) -> JsonDict:
    """
    音频调优请求的入口函数。

    工作流程：
    1. 读取上传音频并解码为波形数据。
    2. 使用 LLM（或关键字回退方案）解析用户的 prompt，提取风格 ID 和目标电平。
    3. 调用 orchestrator（编排器）执行核心调优循环。
    4. 包装处理结果，返回包含调优后音频、处理历史和元数据的结构化 JSON。
    """
    # 记录函数开始执行的 CPU 时间，用于后续计算总耗时
    started = time.perf_counter()

    # 初始化模式，默认为 "agent" 智能体模式
    requested_mode = str(mode or "agent")
    resolved_mode = "agent"

    # 定义根追踪跨度（Span）的名称
    root_span = SPAN_RUN_AUDIO_TUNE_ROOT

    # --- 开启根链路追踪 ---
    with _trace_span(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=root_span,
            kind="service",
            io_in={
                "filename": getattr(upload_file, "filename", "upload.wav"),
                "requested_mode": requested_mode,
                "max_steps": max_steps,
                "min_step_ms": min_step_ms,
                "prompt_len": len(str(prompt or "").strip()),
                "use_llm": use_llm,
                "llm_api_key_present": bool(str(llm_api_key or "").strip()),
            },
    ):
        # --- 步骤 1: 读取上传文件的原始字节 ---
        try:
            with _trace_span(
                    request_id=request_id,
                    trace_id=trace_id,
                    root_span=root_span,
                    span=SPAN_UPLOAD_READ,
                    parent_span=root_span,
                    kind="io",
            ):
                raw = _read_upload_bytes(upload_file)
        except Exception as e:
            # 读取失败：记录异常并返回标准的错误响应
            logger.exception("run_audio_tune.upload_read_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="upload_read_failed",
                message=str(e),
            )

        # 检查文件是否为空
        if not raw:
            logger.error("run_audio_tune.empty_upload")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="empty_upload",
                message="uploaded file is empty",
            )

        # --- 步骤 2: 音频解码 ---
        try:
            with _trace_span(
                    request_id=request_id,
                    trace_id=trace_id,
                    root_span=root_span,
                    span=SPAN_AUDIO_DECODE,
                    parent_span=root_span,
                    kind="io",
                    io_in={"raw_bytes_len": len(raw)},
            ):
                # 将字节流转换为浮点数数组(audio)和采样率(sr)
                audio, sr = _decode_audio_bytes(raw)
        except Exception as e:
            # 解码失败：通常是音频格式不支持或文件损坏
            logger.exception("run_audio_tune.audio_decode_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="audio_decode_failed",
                message=str(e),
            )

        # --- 步骤 3: 提示词解析 ---
        prompt_text = str(prompt or "").strip()
        with _trace_span(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_PROMPT_RESOLVE_STYLE,
                parent_span=root_span,
                kind="compute",
                io_in={"prompt_len": len(prompt_text)},
        ):
            # 解析意图：得到格式化后的 Prompt、风格标识符和目标参考电平
            parsed_prompt, style_id, target_center = _resolve_style_and_target(
                prompt_text=prompt_text,
                llm_api_key=llm_api_key,
            )

        # 确定 LLM 是否可用：解析布尔开关并获取 API Key（优先使用请求参数，其次使用环境变量）
        llm_enabled = str(use_llm or "true").strip().lower() in {"1", "true", "yes", "on"}
        api_key_for_step = str(llm_api_key or "").strip() or os.environ.get("LLM_API_KEY", "")

        # --- 步骤 4: 执行编排器（核心调优逻辑） ---
        try:
            with _trace_span(
                    request_id=request_id,
                    trace_id=trace_id,
                    root_span=root_span,
                    span=SPAN_ORCHESTRATOR_RUN,
                    parent_span=root_span,
                    kind="compute",
                    io_in={
                        "style_id": style_id,
                        "target_center_db": target_center,
                        "samplerate": sr,
                        "samples": int(np.asarray(audio).size),
                        "llm_enabled": llm_enabled,
                    },
            ):
                # 运行调优循环，这通常包含多次尝试、评估和参数调整
                result = _run_orchestrator(
                    audio=audio,
                    sr=sr,
                    style_id=style_id,
                    target_center=target_center,
                    max_steps=int(max_steps),
                    min_step_ms=int(min_step_ms),
                    llm_enabled=llm_enabled,
                    api_key_for_step=api_key_for_step,
                    request_id=request_id,
                    trace_id=trace_id,
                    filename=getattr(upload_file, "filename", "upload.wav"),
                )
        except Exception as e:
            # 编排执行失败
            logger.exception("run_audio_tune.orchestrator_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="orchestrator_failed",
                message=str(e),
            )

        # --- 步骤 5: 构建成功的响应结果 ---
        total_elapsed = (time.perf_counter() - started) * 1000.0  # 计算总耗时（毫秒）
        with _trace_span(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_RESPONSE_BUILD,
                parent_span=root_span,
                kind="compute",
        ):
            out = _build_agent_tune_success_out(
                result=result,
                sr=sr,
                request_id=request_id,
                trace_id=trace_id,
                requested_mode=requested_mode,
                resolved_mode=resolved_mode,
                llm_enabled=llm_enabled,
                api_key_for_step=api_key_for_step,
                prompt_text=prompt_text,
                parsed_prompt=parsed_prompt,
                style_id=style_id,
                target_center=target_center,
                max_steps=int(max_steps),
                min_step_ms=int(min_step_ms),
                total_elapsed=float(total_elapsed),
            )

        # --- 步骤 6: 发送链路摘要日志 ---
        _trace_emit(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=root_span,
            stage="summary",
            status="ok",
            kind="summary",
            io={
                "out": {
                    "ok": bool(out.get("ok")),
                    "mode": out.get("mode"),
                    "history_len": len(out.get("history") or []),
                    "actions_len": len(out.get("actions") or []),
                    "best_step": out.get("best_step"),
                    "best_score": out.get("best_score"),
                    "stop_reason": out.get("stop_reason"),
                    "total_elapsed_ms": round(float(total_elapsed), 2),
                }
            },
        )

        return out


def _as_json_dict(value: Any) -> JsonDict | None:
    if isinstance(value, dict):
        return cast(JsonDict, value)
    return None


def _as_json_list(value: Any) -> list[Any] | None:
    if isinstance(value, list):
        return cast(list[Any], value)
    return None


def _llm_parse_trace(
    *,
    attempted: bool,
    source: str,
    reason: str,
    model_name: str,
    api_url: str,
    elapsed_ms: float,
    error: str | None = None,
) -> JsonDict:
    trace: JsonDict = {
        "stage": "llm_parse",
        "provider": "openai_compatible",
        "attempted": attempted,
        "source": source,
        "reason": reason,
        "elapsed_ms": elapsed_ms,
        "model": model_name,
        "api_url": api_url,
    }
    if error is not None:
        trace["error"] = error
    return trace


def _style_fallback_with_trace(
    *,
    prompt: str,
    reason: str,
    model_name: str,
    api_url: str,
    attempted: bool,
    elapsed_ms: float,
    error: str | None = None,
) -> dict[str, Any]:
    fallback = parse_style_from_prompt(prompt)
    fallback["llm_trace"] = [
        _llm_parse_trace(
            attempted=attempted,
            source="keyword_fallback",
            reason=reason,
            model_name=model_name,
            api_url=api_url,
            elapsed_ms=elapsed_ms,
            error=error,
        )
    ]
    return fallback


def _extract_text_from_messages_response(data: JsonDict) -> str | None:
    output = _as_json_list(data.get("output"))
    if not output:
        return None
    for item in output:
        item_dict = _as_json_dict(item)
        if item_dict is None:
            continue
        content = item_dict.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
        content_list = _as_json_list(content)
        if content_list:
            for part in content_list:
                part_dict = _as_json_dict(part)
                if part_dict is None:
                    continue
                txt = part_dict.get("text")
                if isinstance(txt, str) and txt.strip():
                    return txt.strip()
    return None


def _parse_openai_style_response(raw: str) -> JsonDict | None:
    try:
        data = _as_json_dict(json.loads(raw))
        if data is None:
            return None

        choices = _as_json_list(data.get("choices"))
        if choices:
            first = _as_json_dict(choices[0])
            if first is not None:
                message = _as_json_dict(first.get("message"))
                if message is not None:
                    content = message.get("content")
                    if isinstance(content, str) and content.strip():
                        inner = _as_json_dict(json.loads(content))
                        if inner is not None:
                            return inner
                    if isinstance(content, dict):
                        txt = content.get("text")
                        if isinstance(txt, str) and txt.strip():
                            inner = _as_json_dict(json.loads(txt))
                            if inner is not None:
                                return inner

        msg_text = _extract_text_from_messages_response(data)
        if isinstance(msg_text, str) and msg_text.strip():
            inner = _as_json_dict(json.loads(msg_text))
            if inner is not None:
                return inner

        output_text = data.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            inner = _as_json_dict(json.loads(output_text))
            if inner is not None:
                return inner

        return None
    except Exception:
        return None


def _build_llm_parse_success(
    *,
    prompt: str,
    parsed: JsonDict,
    model_name: str,
    api_url: str,
    elapsed_ms: float,
) -> JsonDict:
    fallback_style_id = parse_style_from_prompt(prompt).get("style_id")
    parsed_style_id = parsed.get("parsed_style_id")
    style_id_raw = parsed_style_id if parsed_style_id else parsed.get("style_id")
    style_id = style_id_raw if style_id_raw else fallback_style_id

    confidence = float(parsed.get("confidence") or 0.0)
    reason_raw = parsed.get("reason")
    reason = str(reason_raw) if reason_raw else "llm_parsed"

    matched_raw = parsed.get("matched")
    matched = _as_json_list(matched_raw) or []

    scores_raw = parsed.get("scores")
    scores = _as_json_dict(scores_raw) or {}

    suggested_raw = _as_json_dict(parsed.get("suggested_tuning"))
    if suggested_raw is None:
        suggested_raw = _as_json_dict(parsed.get("suggested"))
    suggested = suggested_raw or {}

    return {
        "style_id": style_id,
        "confidence": max(0.0, min(1.0, confidence)),
        "matched": matched,
        "scores": scores,
        "reason": reason,
        "suggested_tuning": suggested,
        "llm_trace": [
            _llm_parse_trace(
                attempted=True,
                source="llm",
                reason="llm_success",
                model_name=model_name,
                api_url=api_url,
                elapsed_ms=elapsed_ms,
            )
        ],
    }


def _mask_api_key_for_log(api_key: str) -> str:
    key = str(api_key or "")
    if len(key) <= 8:
        return "***"
    return f"{key[:4]}...{key[-4:]}"


def llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> JsonDict:
    """使用外部 LLM 解析自由文本的风格提示。

    尝试调用一个与 OpenAI 兼容的端点（通过环境变量配置）。在调用失败
    或者没有 API key 时，使用关键字回退（keyword fallback）将提示映射到
    预定义的 style ID。返回值中始终包含 `llm_trace`，用于记录是否尝试
    调用 LLM 及在何种情况下回退。
    """
    model_name = os.environ.get("LLM_MODEL", "Gemini-2.5-pro")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )

    req_id, trc_id = _current_trace_ids()
    root_span = SPAN_LLM_PARSE_ROOT

    with _trace_span(
        request_id=req_id,
        trace_id=trc_id,
        root_span=root_span,
        span=root_span,
        kind="service",
        io_in={"prompt_len": len(str(prompt or "").strip()), "api_url": api_url, "model": model_name},
    ):
        if not api_key or not prompt.strip():
            out = _style_fallback_with_trace(
                prompt=prompt,
                reason="missing_api_key_or_empty_prompt",
                model_name=model_name,
                api_url=api_url,
                attempted=False,
                elapsed_ms=0.0,
            )
            _trace_emit(
                request_id=req_id,
                trace_id=trc_id,
                root_span=root_span,
                span=root_span,
                stage="summary",
                status="ok",
                kind="summary",
                fields={"fallback_reason": "missing_api_key_or_empty_prompt"},
                io={"out": {"style_id": out.get("style_id"), "confidence": out.get("confidence")}},
            )
            return out

        system_msg = (
            "You are an assistant that maps free-text audio style prompts to a known set of"
            " style IDs: natural_chat, clear_bright, warm_close, radio_host."
            " Respond with JSON only with keys: parsed_style_id, confidence (0-1), reason,"
            " matched (list of keywords you matched), scores (map of style->score),"
            " optional suggested_tuning (gain_db, eq_low_db, eq_presence_db, compressor_ratio, compressor_threshold_db, noise_reduction, gate_db)."
        )
        user_msg = f"Prompt: {prompt}\n\nReturn the JSON object only."

        if "/v1/messages" in api_url:
            payload: JsonDict = {
                "model": model_name,
                "input": [
                    {"role": "system", "content": [{"type": "text", "text": system_msg}]},
                    {"role": "user", "content": [{"type": "text", "text": user_msg}]},
                ],
                "temperature": 0.2,
                "max_output_tokens": 10240,
            }
        else:
            payload = {
                "model": model_name,
                "messages": [
                    {"role": "system", "content": system_msg},
                    {"role": "user", "content": user_msg},
                ],
                "temperature": 0.2,
                "max_tokens": 10240,
            }

        headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
        _log_info(
            "llm_parse_prompt_request api_url=%s model=%s api_key=%s payload=%s",
            api_url,
            model_name,
            _mask_api_key_for_log(api_key),
            json.dumps(payload, ensure_ascii=False),
        )

        started = time.perf_counter()
        raw = ""
        try:
            with _trace_span(
                request_id=req_id,
                trace_id=trc_id,
                root_span=root_span,
                span=SPAN_LLM_PARSE_HTTP,
                parent_span=root_span,
                kind="external_call",
                io_in={"api_url": api_url, "model": model_name},
            ):
                req = urllib.request.Request(
                    api_url,
                    data=json.dumps(payload).encode("utf-8"),
                    headers=headers,
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=15) as resp:
                    raw = resp.read().decode("utf-8")

            _log_info(
                "llm_parse_prompt_response api_url=%s model=%s raw=%s",
                api_url,
                model_name,
                raw,
            )

            with _trace_span(
                request_id=req_id,
                trace_id=trc_id,
                root_span=root_span,
                span=SPAN_LLM_PARSE_PARSE_RESPONSE,
                parent_span=root_span,
                kind="compute",
            ):
                parsed = _parse_openai_style_response(raw)

            elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
            if not isinstance(parsed, dict):
                out = _style_fallback_with_trace(
                    prompt=prompt,
                    reason="llm_content_not_json",
                    model_name=model_name,
                    api_url=api_url,
                    attempted=True,
                    elapsed_ms=elapsed_ms,
                )
                _trace_emit(
                    request_id=req_id,
                    trace_id=trc_id,
                    root_span=root_span,
                    span=root_span,
                    stage="summary",
                    status="ok",
                    kind="summary",
                    fields={"fallback_reason": "llm_content_not_json"},
                    io={"out": {"style_id": out.get("style_id"), "confidence": out.get("confidence")}},
                )
                return out

            out = _build_llm_parse_success(
                prompt=prompt,
                parsed=parsed,
                model_name=model_name,
                api_url=api_url,
                elapsed_ms=elapsed_ms,
            )
            _trace_emit(
                request_id=req_id,
                trace_id=trc_id,
                root_span=root_span,
                span=root_span,
                stage="summary",
                status="ok",
                kind="summary",
                io={"out": {"style_id": out.get("style_id"), "confidence": out.get("confidence")}},
            )
            return out

        except urllib.error.HTTPError as exc:
            err_body = ""
            try:
                err_body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                err_body = ""
            _log_warning(
                "llm_parse_prompt_http_error api_url=%s model=%s status=%s body=%s",
                api_url,
                model_name,
                getattr(exc, "code", None),
                err_body,
            )
            out = _style_fallback_with_trace(
                prompt=prompt,
                reason="llm_http_error",
                model_name=model_name,
                api_url=api_url,
                attempted=True,
                elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
                error=str(exc),
            )
            _trace_emit(
                request_id=req_id,
                trace_id=trc_id,
                root_span=root_span,
                span=root_span,
                stage="summary",
                status="error",
                kind="summary",
                fields={"error": str(exc), "fallback_reason": "llm_http_error"},
                io={"out": {"style_id": out.get("style_id"), "confidence": out.get("confidence")}},
            )
            return out
        except Exception as exc:
            _log_warning(
                "llm_parse_prompt_exception api_url=%s model=%s error=%s",
                api_url,
                model_name,
                str(exc),
            )
            out = _style_fallback_with_trace(
                prompt=prompt,
                reason="llm_exception",
                model_name=model_name,
                api_url=api_url,
                attempted=True,
                elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
                error=str(exc),
            )
            _trace_emit(
                request_id=req_id,
                trace_id=trc_id,
                root_span=root_span,
                span=root_span,
                stage="summary",
                status="error",
                kind="summary",
                fields={"error": str(exc), "fallback_reason": "llm_exception"},
                io={"out": {"style_id": out.get("style_id"), "confidence": out.get("confidence")}},
            )
            return out


def _emit_ab_judge_started(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    mime_type: str,
    prompt: str,
) -> None:
    notify_fn(
        {
            "event_type": "ab_judge_started",
            "request_id": request_id,
            "trace_id": trace_id,
            "source": "api.server",
            "payload": {
                "mime_type": mime_type,
                "prompt_len": len(prompt),
            },
        }
    )


def _emit_ab_judge_completed(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    payload: JsonDict,
) -> None:
    notify_fn(
        {
            "event_type": "ab_judge_completed",
            "request_id": request_id,
            "trace_id": trace_id,
            "source": "api.server",
            "payload": payload,
        }
    )


def _ab_judge_error_code(message: str) -> str:
    if message.startswith("ab_judge_missing_api_key"):
        return "ab_judge_missing_api_key"
    if message.startswith("ab_judge_gateway_error"):
        return "ab_judge_gateway_error"
    if message.startswith("ab_judge_http_error"):
        return "ab_judge_http_error"
    if message.startswith("ab_judge_network_error"):
        return "ab_judge_network_error"
    if message.startswith("ab_judge_parse_failed"):
        return "ab_judge_parse_failed"
    return "ab_judge_failed"


def _build_ab_judge_success_response(
    *,
    judge: JsonDict,
    request_id: str,
    trace_id: str,
) -> JsonDict:
    winner = str(judge.get("winner") or "tie")
    confidence = float(judge.get("confidence") or 0.0)
    reason = str(judge.get("reason") or "")
    scores = judge.get("scores") or {"before": 0.0, "after": 0.0}
    elapsed_ms = float(judge.get("elapsed_ms") or 0.0)
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "winner": winner,
        "confidence": confidence,
        "reason": reason,
        "scores": scores,
        "elapsed_ms": elapsed_ms,
        "model": judge.get("model"),
        "api_url": judge.get("api_url"),
    }


def make_ab_judge_result(
    *,
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn: NotifyFn,
    err_builder: ErrBuilderFn,
) -> JsonDict:
    import base64

    """调用基于 LLM 的评判器生成 A/B 比较结果。

    将 before/after 两段音频编码为 base64，调用 `llm_adapter.llm_ab_judge_audio_pair`
    获取评判结果。成功时返回本地构建的成功响应，失败时使用传入的
    `err_builder` 返回统一错误格式。
    """

    if not str(prompt or "").strip() or not before_bytes or not after_bytes:
        return err_builder(
            code="ab_judge_invalid_request",
            message="ab_judge_invalid_request: prompt and audio files are required",
            request_id=request_id,
            trace_id=trace_id,
        )

    before_b64 = base64.b64encode(before_bytes).decode("ascii")
    after_b64 = base64.b64encode(after_bytes).decode("ascii")

    _emit_ab_judge_started(
        notify_fn=notify_fn,
        request_id=request_id,
        trace_id=trace_id,
        mime_type=mime_type,
        prompt=prompt,
    )

    try:
        judge = llm_adapter.llm_ab_judge_audio_pair(
            prompt=prompt,
            before_audio_base64=before_b64,
            after_audio_base64=after_b64,
            mime_type=str(mime_type or "audio/wav").strip() or "audio/wav",
            api_key_override=(str(llm_api_key or "").strip() or None),
        )
        out = _build_ab_judge_success_response(
            judge=judge,
            request_id=request_id,
            trace_id=trace_id,
        )
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "ok": True,
                "winner": out["winner"],
                "confidence": out["confidence"],
                "elapsed_ms": out["elapsed_ms"],
            },
        )
        return out
    except Exception as exc:
        message = str(exc)
        code = _ab_judge_error_code(message)
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={"ok": False, "error_code": code, "error": message},
        )
        return err_builder(code=code, message=message, request_id=request_id, trace_id=trace_id)
