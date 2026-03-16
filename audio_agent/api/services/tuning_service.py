import time
from typing import Any

import numpy as np

from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.api.services import tuning_llm
from audio_agent.api.tune.response_builder import postprocess_tune_service_output
from audio_agent.api import events as api_events


def _emit_trace(request_id: str, trace_id: str, span: str, stage: str, status: str, **fields: Any) -> None:
    payload_fields = dict(fields)
    io_payload = payload_fields.pop("io", {})
    if not isinstance(io_payload, dict):
        io_payload = {}
    api_events.notify(
        api_events.build_trace_event(
            request_id=request_id,
            trace_id=trace_id,
            source="api.tuning_service",
            span=span,
            stage=stage,
            status=status,
            fields=payload_fields,
            io=io_payload,
        )
    )


def _trace_start(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    io_in: dict[str, Any],
    **fields: Any,
) -> float:
    started = time.perf_counter()
    _emit_trace(
        request_id,
        trace_id,
        span,
        "start",
        "ok",
        io={"in": io_in},
        **fields,
    )
    return started


def _trace_end_ok(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    started: float,
    io_out: dict[str, Any],
    **fields: Any,
) -> None:
    _emit_trace(
        request_id,
        trace_id,
        span,
        "end",
        "ok",
        elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
        io={"out": io_out},
        **fields,
    )


def _trace_end_error(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    started: float,
    error: Exception,
) -> None:
    _emit_trace(
        request_id,
        trace_id,
        span,
        "end",
        "error",
        error=str(error),
        elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
    )


def _build_tune_service_io(
    *,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    upload_file: Any,
) -> dict[str, Any]:
    return {
        "mode": mode,
        "max_steps": max_steps,
        "min_step_ms": min_step_ms,
        "prompt_len": len(str(prompt or "")),
        "use_llm": use_llm,
        "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        "filename": getattr(upload_file, "filename", "<unknown>"),
    }


def safe_json_float(value: Any):
    val = float(value)
    return val if np.isfinite(val) else None


def clamp_int(value: Any, default: int, min_v: int, max_v: int) -> int:
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    return max(min_v, min(max_v, parsed))


def extract_stream_params(payload: dict) -> dict:
    return {
        "samplerate": clamp_int(payload.get("samplerate", 48000), 48000, 8000, 192000),
        "channels": clamp_int(payload.get("channels", 1), 1, 1, 2),
        "frames_per_block": clamp_int(payload.get("frames_per_block", 4800), 4800, 256, 96000),
        "loops": clamp_int(payload.get("loops", 5), 5, 1, 20),
    }


def collect_stream_metrics(stream, frames_per_block: int, loops: int, samplerate: int):
    iterations = []
    rms_values = []
    peak_values = []
    for _ in range(loops):
        chunk = stream.read(frames_per_block)
        data = chunk[0] if isinstance(chunk, tuple) else chunk
        arr = np.asarray(data, dtype=np.float64).reshape(-1)
        rms_value = safe_json_float(rms_db(arr))
        peak_value = safe_json_float(peak_db(arr))
        bands = band_levels_db(arr, samplerate=samplerate)
        band_values = {k: safe_json_float(v) for k, v in bands.items()}
        iterations.append({"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values})
        rms_values.append(rms_value)
        peak_values.append(peak_value)
    return iterations, rms_values, peak_values


def build_summary(rms_values: list, peak_values: list, elapsed_ms: float) -> dict:
    finite_rms = [v for v in rms_values if v is not None]
    finite_peak = [v for v in peak_values if v is not None]
    return {
        "avg_rms_db": (safe_json_float(np.mean(finite_rms)) if finite_rms else None),
        "avg_peak_db": (safe_json_float(np.mean(finite_peak)) if finite_peak else None),
        "elapsed_ms": float(elapsed_ms),
    }


def style_from_prompt(prompt: str) -> dict:
    return tuning_llm.parse_style_from_prompt(prompt)


def llm_parse_prompt(prompt: str, api_key_override: str | None = None) -> dict:
    return tuning_llm.llm_parse_prompt(prompt=prompt, api_key_override=api_key_override)


def run_audio_tune(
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
) -> dict:
    span = "tuning_service.run_audio_tune"
    started = _trace_start(
        request_id=request_id,
        trace_id=trace_id,
        span=span,
        mode=mode,
        io_in=_build_tune_service_io(
            mode=mode,
            max_steps=max_steps,
            min_step_ms=min_step_ms,
            prompt=prompt,
            use_llm=use_llm,
            llm_api_key=llm_api_key,
            upload_file=upload_file,
        ),
    )
    try:
        out = tuning_llm.run_audio_tune(
            upload_file=upload_file,
            mode=mode,
            max_steps=max_steps,
            min_step_ms=min_step_ms,
            prompt=prompt,
            use_llm=use_llm,
            llm_api_key=llm_api_key,
            request_id=request_id,
            trace_id=trace_id,
            logger=logger,
        )
        out = postprocess_tune_service_output(
            out=out,
            request_id=request_id,
            trace_id=trace_id,
            requested_mode=str(mode or "agent"),
            resolved_mode="agent",
            max_steps=max_steps,
        )
        _trace_end_ok(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            io_out={
                "ok": bool((out or {}).get("ok")),
                "mode_requested": (out or {}).get("mode_requested"),
                "mode_resolved": (out or {}).get("mode_resolved"),
                "history_len": len((out or {}).get("history") or []),
                "actions_len": len((out or {}).get("actions") or []),
            },
        )
        return out
    except Exception as e:
        _trace_end_error(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            error=e,
        )
        raise


def make_ab_judge_result(
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn,
    err_builder,
) -> dict:
    span = "tuning_service.make_ab_judge_result"
    started = _trace_start(
        request_id=request_id,
        trace_id=trace_id,
        span=span,
        mime_type=mime_type,
        io_in={
            "prompt_len": len(str(prompt or "")),
            "before_bytes_len": len(before_bytes),
            "after_bytes_len": len(after_bytes),
            "mime_type": mime_type,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
    )
    try:
        out = tuning_llm.make_ab_judge_result(
            prompt=prompt,
            before_bytes=before_bytes,
            after_bytes=after_bytes,
            mime_type=mime_type,
            llm_api_key=llm_api_key,
            request_id=request_id,
            trace_id=trace_id,
            notify_fn=notify_fn,
            err_builder=err_builder,
        )
        _trace_end_ok(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            io_out={
                "ok": bool((out or {}).get("ok")),
                "winner": (out or {}).get("winner"),
                "confidence": (out or {}).get("confidence"),
                "elapsed_ms": (out or {}).get("elapsed_ms"),
            },
        )
        return out
    except Exception as e:
        _trace_end_error(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            error=e,
        )
        raise
