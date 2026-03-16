import os
import time
import logging
from typing import Any

import numpy as np
from scipy.io import wavfile  # type: ignore[import-untyped]

from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.api.services import tuning_llm
from audio_agent.api.style_presets import STYLE_PRESETS, target_center_db
from audio_agent.api.tune.prompt_parser import style_from_prompt as parse_style_from_prompt
from audio_agent.api import events as api_events

logger = logging.getLogger("audio_agent.api.services.tuning_service")


def _emit_trace(request_id: str, trace_id: str, span: str, stage: str, status: str, **fields: Any) -> None:
    payload_fields = dict(fields)
    io_payload = payload_fields.pop("io", {})
    if not isinstance(io_payload, dict):
        io_payload = {}
    api_events.notify(
        {
            "event_type": "trace_span",
            "request_id": request_id,
            "trace_id": trace_id,
            "source": "api.tuning_service",
            "span": span,
            "stage": stage,
            "status": status,
            "payload": {"span": span, "stage": stage, "status": status, "fields": payload_fields},
            "io": io_payload,
        }
    )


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
    return parse_style_from_prompt(prompt)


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
    started = time.perf_counter()
    _emit_trace(
        request_id,
        trace_id,
        "tuning_service.run_audio_tune",
        "start",
        "ok",
        mode=mode,
        io={
            "in": {
                "mode": mode,
                "max_steps": max_steps,
                "min_step_ms": min_step_ms,
                "prompt_len": len(str(prompt or "")),
                "use_llm": use_llm,
                "llm_api_key_present": bool(str(llm_api_key or "").strip()),
                "filename": getattr(upload_file, "filename", "<unknown>"),
            }
        },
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
        _emit_trace(
            request_id,
            trace_id,
            "tuning_service.run_audio_tune",
            "end",
            "ok",
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            io={
                "out": {
                    "ok": bool((out or {}).get("ok")),
                    "mode_requested": (out or {}).get("mode_requested"),
                    "mode_resolved": (out or {}).get("mode_resolved"),
                    "history_len": len((out or {}).get("history") or []),
                    "actions_len": len((out or {}).get("actions") or []),
                }
            },
        )
        return out
    except Exception as e:
        _emit_trace(
            request_id,
            trace_id,
            "tuning_service.run_audio_tune",
            "end",
            "error",
            error=str(e),
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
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
    started = time.perf_counter()
    _emit_trace(
        request_id,
        trace_id,
        "tuning_service.make_ab_judge_result",
        "start",
        "ok",
        mime_type=mime_type,
        io={
            "in": {
                "prompt_len": len(str(prompt or "")),
                "before_bytes_len": len(before_bytes),
                "after_bytes_len": len(after_bytes),
                "mime_type": mime_type,
                "llm_api_key_present": bool(str(llm_api_key or "").strip()),
            }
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
        _emit_trace(
            request_id,
            trace_id,
            "tuning_service.make_ab_judge_result",
            "end",
            "ok",
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            io={
                "out": {
                    "ok": bool((out or {}).get("ok")),
                    "winner": (out or {}).get("winner"),
                    "confidence": (out or {}).get("confidence"),
                    "elapsed_ms": (out or {}).get("elapsed_ms"),
                }
            },
        )
        return out
    except Exception as e:
        _emit_trace(
            request_id,
            trace_id,
            "tuning_service.make_ab_judge_result",
            "end",
            "error",
            error=str(e),
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )
        raise
