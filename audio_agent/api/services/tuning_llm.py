from __future__ import annotations

import io
import json
import os
import time
import wave
import base64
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
SPAN_AUTO_JUDGE_INSPECT = "auto_judge.inspect"
SPAN_AUTO_JUDGE_DEGRADED = "auto_judge.degraded"
SPAN_AUTO_JUDGE_RAISE_ERROR = "auto_judge.raise_error"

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


def _log_error(msg: str, *args: Any) -> None:
    req_id, trc_id = _current_trace_ids()
    logger.error(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def _to_mono_float64(audio: np.ndarray) -> np.ndarray:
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


def _emit_event_compat(
    event_type: str, request_id: str, trace_id: str, payload: dict[str, Any]
) -> None:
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
        pass

    try:
        import soundfile as sf  # type: ignore

        data, sr = sf.read(io.BytesIO(raw), always_2d=False)
        return _to_mono_float64(np.asarray(data)), int(sr)
    except Exception as e:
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


def _build_error_out(
    *, request_id: str, trace_id: str, code: str, message: str
) -> JsonDict:
    return {
        "ok": False,
        "request_id": request_id,
        "trace_id": trace_id,
        "error": {"code": str(code), "message": str(message)},
    }


def _resolve_style_and_target(
    *, prompt_text: str, llm_api_key: str
) -> tuple[dict[str, Any], str, float]:
    parsed_prompt = llm_parse_prompt(
        prompt_text, api_key_override=(llm_api_key or None)
    )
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
    upload_file,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    logger,
) -> JsonDict:
    started = time.perf_counter()
    requested_mode = str(mode or "agent")
    resolved_mode = "agent"
    root_span = SPAN_RUN_AUDIO_TUNE_ROOT

    _log_info(
        "run_audio_tune_enter request_id=%s trace_id=%s mode=%s max_steps=%s min_step_ms=%s prompt_len=%s use_llm=%s llm_api_key_present=%s",
        request_id,
        trace_id,
        requested_mode,
        max_steps,
        min_step_ms,
        len(str(prompt or "").strip()),
        use_llm,
        bool(str(llm_api_key or "").strip()),
    )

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
            _log_info("run_audio_tune_upload_read_ok bytes=%s", len(raw))
        except Exception as e:
            logger.exception("run_audio_tune.upload_read_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="upload_read_failed",
                message=str(e),
            )

        if not raw:
            logger.error("run_audio_tune.empty_upload")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="empty_upload",
                message="uploaded file is empty",
            )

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
                audio, sr = _decode_audio_bytes(raw)
            _log_info(
                "run_audio_tune_audio_decode_ok samplerate=%s samples=%s",
                sr,
                int(np.asarray(audio).size),
            )
        except Exception as e:
            logger.exception("run_audio_tune.audio_decode_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="audio_decode_failed",
                message=str(e),
            )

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
            parsed_prompt, style_id, target_center = _resolve_style_and_target(
                prompt_text=prompt_text,
                llm_api_key=llm_api_key,
            )
        _log_info(
            "run_audio_tune_style_resolved style_id=%s target_center=%s",
            style_id,
            target_center,
        )

        llm_enabled = str(use_llm or "true").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        api_key_for_step = str(llm_api_key or "").strip() or os.environ.get(
            "LLM_API_KEY", ""
        )
        _log_info(
            "run_audio_tune_llm_flags llm_enabled=%s api_key_present=%s",
            llm_enabled,
            bool(api_key_for_step),
        )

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
            _log_info(
                "run_audio_tune_orchestrator_ok result_keys=%s",
                (
                    list(result.keys())
                    if isinstance(result, dict)
                    else type(result).__name__
                ),
            )
        except Exception as e:
            logger.exception("run_audio_tune.orchestrator_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="orchestrator_failed",
                message=str(e),
            )

        total_elapsed = (time.perf_counter() - started) * 1000.0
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

        if isinstance(out, dict):
            prompt_for_judge = str(prompt_text or "").strip()
            if prompt_for_judge:
                try:
                    after_b64 = out.get("audio_base64")
                    after_bytes = (
                        base64.b64decode(after_b64)
                        if isinstance(after_b64, str) and after_b64.strip()
                        else b""
                    )
                except Exception:
                    after_bytes = b""

                auto_result = make_ab_judge_result(
                    prompt=prompt_for_judge,
                    before_bytes=raw,
                    after_bytes=after_bytes,
                    mime_type="audio/wav",
                    llm_api_key=api_key_for_step,
                    request_id=request_id,
                    trace_id=trace_id,
                    notify_fn=api_events.notify,
                    err_builder=_build_error_out,
                )

                if isinstance(auto_result, dict) and auto_result.get("ok") is True:
                    out["auto_judge"] = {
                        "enabled": True,
                        "ok": True,
                        "winner": auto_result.get("winner"),
                        "confidence": auto_result.get("confidence"),
                        "reason": auto_result.get("reason"),
                        "scores": auto_result.get("scores"),
                        "elapsed_ms": auto_result.get("elapsed_ms"),
                        "model": auto_result.get("model"),
                        "api_url": auto_result.get("api_url"),
                    }
                else:
                    err_obj = (
                        auto_result.get("error")
                        if isinstance(auto_result, dict)
                        and isinstance(auto_result.get("error"), dict)
                        else {}
                    )
                    code = str(err_obj.get("code") or "ab_judge_failed")
                    message = str(err_obj.get("message") or "").strip()
                    out["auto_judge"] = {
                        "enabled": True,
                        "ok": False,
                        "error_code": code,
                        "reason": code,
                        "error_detail": message,
                    }

        _log_info(
            "run_audio_tune_out_built ok=%s mode=%s keys=%s",
            bool(out.get("ok")) if isinstance(out, dict) else None,
            out.get("mode") if isinstance(out, dict) else None,
            list(out.keys()) if isinstance(out, dict) else type(out).__name__,
        )

        auto_judge = out.get("auto_judge") if isinstance(out, dict) else None
        _log_info(
            "run_audio_tune_auto_judge_raw type=%s value=%s",
            type(auto_judge).__name__,
            json.dumps(auto_judge, ensure_ascii=False, default=str),
        )

        if isinstance(auto_judge, dict):
            _log_info(
                "run_audio_tune_auto_judge_fields enabled=%s ok=%s error_code=%s reason=%s",
                bool(auto_judge.get("enabled")),
                bool(auto_judge.get("ok")),
                str(auto_judge.get("error_code") or ""),
                str(auto_judge.get("reason") or ""),
            )

            _trace_emit(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_AUTO_JUDGE_INSPECT,
                parent_span=root_span,
                stage="summary",
                status="ok",
                kind="summary",
                fields={
                    "enabled": bool(auto_judge.get("enabled")),
                    "ok": bool(auto_judge.get("ok")),
                    "error_code": str(auto_judge.get("error_code") or ""),
                    "reason": str(auto_judge.get("reason") or ""),
                },
                io={
                    "out": {
                        "auto_judge": {
                            "enabled": bool(auto_judge.get("enabled")),
                            "ok": bool(auto_judge.get("ok")),
                            "error_code": str(auto_judge.get("error_code") or ""),
                            "reason": str(auto_judge.get("reason") or ""),
                            "error_detail": str(auto_judge.get("error_detail") or ""),
                            "provider_error": str(
                                auto_judge.get("provider_error") or ""
                            ),
                        }
                    }
                },
            )

        if (
            isinstance(auto_judge, dict)
            and auto_judge.get("enabled")
            and not auto_judge.get("ok")
        ):
            raw_error_code = str(
                auto_judge.get("error_code") or "ab_judge_failed"
            ).strip()
            reason = str(auto_judge.get("reason") or "ab_judge_failed").strip()

            if (
                raw_error_code == "ab_judge_unknown"
                and reason == "ab_judge_missing_result"
            ):
                error_code = "ab_judge_failed"
            else:
                error_code = raw_error_code or "ab_judge_failed"

            error_detail = str(auto_judge.get("error_detail") or "").strip()
            provider_error = str(auto_judge.get("provider_error") or "").strip()
            if not error_detail and reason == "ab_judge_missing_result":
                error_detail = "auto_judge result missing from response"

            message = f"ab_judge_failed: reason={reason}"
            if error_detail:
                message += f" | detail={error_detail}"
            if provider_error:
                message += f" | provider_error={provider_error}"

            _log_info(
                "run_audio_tune_auto_judge_decision error_code=%s reason=%s detail=%s provider_error=%s",
                error_code,
                reason,
                error_detail,
                provider_error,
            )

            _log_warning(
                "auto_judge_failed_degraded error_code=%s reason=%s error_detail=%s provider_error=%s",
                error_code,
                reason,
                error_detail,
                provider_error,
            )
            _trace_emit(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_AUTO_JUDGE_DEGRADED,
                parent_span=root_span,
                stage="summary",
                status="ok",
                kind="summary",
                fields={
                    "error_code": error_code,
                    "reason": reason,
                },
                io={
                    "out": {
                        "degraded": True,
                        "continue_main_tune": True,
                        "message": message,
                    }
                },
            )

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

        _log_info(
            "run_audio_tune_exit ok=%s total_elapsed_ms=%.2f",
            bool(out.get("ok")) if isinstance(out, dict) else None,
            float(total_elapsed),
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


def _http_error_body_preview(exc: urllib.error.HTTPError, limit: int = 1200) -> str:
    try:
        raw = exc.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
    s = " ".join(str(raw).split())
    if len(s) > limit:
        return s[: limit - 1] + "…"
    return s


def _infer_api_style_from_url(url: str) -> str:
    u = str(url or "").lower()
    if "/chat/completions" in u:
        return "chat_completions"
    if "/responses" in u or "/v1/messages" in u:
        return "responses"
    return "chat_completions"


def _build_prompt_parse_payload(
    *, style: str, model_name: str, system_msg: str, user_msg: str
) -> JsonDict:
    if style == "responses":
        return {
            "model": model_name,
            "input": [
                {"role": "system", "content": [{"type": "text", "text": system_msg}]},
                {"role": "user", "content": [{"type": "text", "text": user_msg}]},
            ],
            "temperature": 0.2,
            "max_output_tokens": 10240,
        }
    return {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }


def llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> JsonDict:
    model_name = os.environ.get("LLM_MODEL", "Gemini-2.5-pro")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    ).strip()
    response_api_url = os.environ.get("LLM_API_Response", "").strip()

    req_id, trc_id = _current_trace_ids()
    root_span = SPAN_LLM_PARSE_ROOT

    with _trace_span(
        request_id=req_id,
        trace_id=trc_id,
        root_span=root_span,
        span=root_span,
        kind="service",
        io_in={
            "prompt_len": len(str(prompt or "").strip()),
            "api_url": api_url,
            "model": model_name,
        },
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
                io={
                    "out": {
                        "style_id": out.get("style_id"),
                        "confidence": out.get("confidence"),
                    }
                },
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
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        attempts: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        def _add_attempt(style: str, url: str) -> None:
            u = str(url or "").strip()
            if not u:
                return
            key = (style, u)
            if key in seen:
                return
            seen.add(key)
            attempts.append(key)

        primary_style = _infer_api_style_from_url(api_url)
        _add_attempt(primary_style, api_url)
        if response_api_url:
            _add_attempt("responses", response_api_url)
        if "/chat/completions" not in api_url.lower():
            _add_attempt(
                "chat_completions",
                "https://modelservice.jdcloud.com/v1/chat/completions",
            )

        _log_info(
            "llm_parse_prompt_request_plan model=%s api_key=%s attempts=%s",
            model_name,
            _mask_api_key_for_log(api_key),
            attempts,
        )

        started = time.perf_counter()
        last_error: str | None = None
        last_error_code = "llm_http_error"

        for idx, (style, url) in enumerate(attempts, start=1):
            payload = _build_prompt_parse_payload(
                style=style,
                model_name=model_name,
                system_msg=system_msg,
                user_msg=user_msg,
            )
            attempt_id = f"{idx}/{len(attempts)}:{style}"
            _log_info(
                "llm_parse_prompt_attempt_start attempt_id=%s url=%s payload=%s",
                attempt_id,
                url,
                json.dumps(payload, ensure_ascii=False),
            )

            raw = ""
            try:
                with _trace_span(
                    request_id=req_id,
                    trace_id=trc_id,
                    root_span=root_span,
                    span=SPAN_LLM_PARSE_HTTP,
                    parent_span=root_span,
                    kind="external_call",
                    io_in={
                        "api_url": url,
                        "model": model_name,
                        "style": style,
                        "attempt_id": attempt_id,
                    },
                ):
                    req = urllib.request.Request(
                        url,
                        data=json.dumps(payload).encode("utf-8"),
                        headers=headers,
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=15) as resp:
                        raw = resp.read().decode("utf-8", errors="replace")

                _log_info(
                    "llm_parse_prompt_attempt_success attempt_id=%s url=%s raw=%s",
                    attempt_id,
                    url,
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
                    last_error = "llm_content_not_json"
                    last_error_code = "llm_content_not_json"
                    _log_warning(
                        "llm_parse_prompt_attempt_parse_failed attempt_id=%s url=%s reason=llm_content_not_json continue=%s",
                        attempt_id,
                        url,
                        idx < len(attempts),
                    )
                    if idx < len(attempts):
                        continue
                    out = _style_fallback_with_trace(
                        prompt=prompt,
                        reason="llm_content_not_json",
                        model_name=model_name,
                        api_url=url,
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
                        io={
                            "out": {
                                "style_id": out.get("style_id"),
                                "confidence": out.get("confidence"),
                            }
                        },
                    )
                    return out

                out = _build_llm_parse_success(
                    prompt=prompt,
                    parsed=parsed,
                    model_name=model_name,
                    api_url=url,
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
                    io={
                        "out": {
                            "style_id": out.get("style_id"),
                            "confidence": out.get("confidence"),
                        }
                    },
                )
                return out

            except urllib.error.HTTPError as exc:
                err_body = _http_error_body_preview(exc)
                last_error = str(exc)
                last_error_code = "llm_http_error"
                _log_warning(
                    "llm_parse_prompt_attempt_http_error attempt_id=%s url=%s status=%s body=%s continue=%s",
                    attempt_id,
                    url,
                    getattr(exc, "code", None),
                    err_body,
                    idx < len(attempts),
                )
                if idx < len(attempts):
                    continue
            except Exception as exc:
                last_error = str(exc)
                last_error_code = "llm_exception"
                _log_warning(
                    "llm_parse_prompt_attempt_exception attempt_id=%s url=%s error=%s continue=%s",
                    attempt_id,
                    url,
                    str(exc),
                    idx < len(attempts),
                )
                if idx < len(attempts):
                    continue

        out = _style_fallback_with_trace(
            prompt=prompt,
            reason=last_error_code,
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error=last_error or last_error_code,
        )
        _trace_emit(
            request_id=req_id,
            trace_id=trc_id,
            root_span=root_span,
            span=root_span,
            stage="summary",
            status="error",
            kind="summary",
            fields={
                "error": last_error or last_error_code,
                "fallback_reason": last_error_code,
            },
            io={
                "out": {
                    "style_id": out.get("style_id"),
                    "confidence": out.get("confidence"),
                }
            },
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
        detail_preview = message[:800]
        _log_error(
            "ab_judge_failed error_code=%s message=%s detail_preview=%s",
            code,
            message,
            detail_preview,
        )
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "ok": False,
                "error_code": code,
                "error": message,
                "error_detail": detail_preview,
            },
        )
        return err_builder(
            code=code,
            message=f"{message} | detail={detail_preview}",
            request_id=request_id,
            trace_id=trace_id,
        )
