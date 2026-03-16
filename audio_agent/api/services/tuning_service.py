import os
import time
from typing import Any

import numpy as np
from scipy.io import wavfile  # type: ignore[import-untyped]

from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.api.services import tuning_llm
from audio_agent.api.style_presets import STYLE_PRESETS, target_center_db
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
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
        "frames_per_block": clamp_int(
            payload.get("frames_per_block", 4800), 4800, 256, 96000
        ),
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
        iterations.append(
            {"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values}
        )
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
    return tuning_llm.run_audio_tune(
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
    return tuning_llm.make_ab_judge_result(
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


def run_virtual_test(payload: dict) -> dict:
    from audio_agent.hardware.backends.miniaudio_virtual import MiniaudioVirtualBackend

    waveform = str(payload.get("waveform", "sine")).strip().lower()
    if waveform not in {"sine", "noise", "sweep"}:
        waveform = "sine"

    amplitude = float(payload.get("amplitude", 0.1))
    amplitude = max(0.0, min(1.0, amplitude))
    freq = float(payload.get("freq", 1000.0))
    if freq <= 0:
        freq = 1000.0
    sweep_end = float(payload.get("sweep_end", 8000.0))
    if sweep_end <= 0:
        sweep_end = 8000.0

    params = extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = MiniaudioVirtualBackend(
        waveform=waveform, amplitude=amplitude, freq=freq, sweep_end=sweep_end
    )
    dev = backend.get_default_input()
    if dev is None:
        return {"ok": False, "error": "virtual input device not available"}

    start = time.perf_counter()
    with backend.open_input_stream(
        dev["id"], samplerate=samplerate, channels=channels
    ) as stream:
        iterations, rms_values, peak_values = collect_stream_metrics(
            stream=stream,
            frames_per_block=frames_per_block,
            loops=loops,
            samplerate=samplerate,
        )
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    return {
        "ok": True,
        "device": {"id": dev.get("id"), "name": dev.get("name")},
        "config": {
            "waveform": waveform,
            "amplitude": amplitude,
            "freq": freq,
            "sweep_end": sweep_end,
            "samplerate": samplerate,
            "channels": channels,
            "frames_per_block": frames_per_block,
            "loops": loops,
        },
        "summary": build_summary(
            rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms
        ),
        "iterations": iterations,
    }


def resolve_mic_device(backend, request_device_id):
    if request_device_id in (None, "", "default"):
        dev = backend.get_default_input()
        if dev is None:
            return None, None, "default microphone not available"
        return (dev.get("id", dev.get("index")), dev.get("name", "default input"), None)

    if isinstance(request_device_id, str) and request_device_id.strip().isdigit():
        request_device_id = int(request_device_id.strip())
    info = backend.get_device_info(request_device_id)
    return request_device_id, info.get("name", str(request_device_id)), None


def run_mic_test(payload: dict) -> dict:
    from audio_agent.hardware.backends.sounddevice_backend import SoundDeviceBackend

    params = extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = SoundDeviceBackend()
    request_device_id = payload.get("device_id", None)
    device_id, device_name, err = resolve_mic_device(backend, request_device_id)
    if err is not None:
        return {"ok": False, "error": err}

    start = time.perf_counter()
    with backend.open_input_stream(
        device_id, samplerate=samplerate, channels=channels
    ) as stream:
        iterations, rms_values, peak_values = collect_stream_metrics(
            stream=stream,
            frames_per_block=frames_per_block,
            loops=loops,
            samplerate=samplerate,
        )
    elapsed_ms = (time.perf_counter() - start) * 1000.0

    return {
        "ok": True,
        "device": {"id": device_id, "name": device_name},
        "config": {
            "samplerate": samplerate,
            "channels": channels,
            "frames_per_block": frames_per_block,
            "loops": loops,
        },
        "summary": build_summary(
            rms_values=rms_values, peak_values=peak_values, elapsed_ms=elapsed_ms
        ),
        "iterations": iterations,
    }


def run_wav_mic_test(payload: dict) -> dict:
    wav_path = str(payload.get("wav_path") or "").strip()
    if not wav_path:
        return {"ok": False, "error": "wav_path is required"}
    if not os.path.exists(wav_path):
        return {"ok": False, "error": f"wav file not found: {wav_path}"}

    sr, data = wavfile.read(wav_path)
    arr = np.asarray(data, dtype=np.float64)
    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    if np.issubdtype(arr.dtype, np.integer):
        max_val = (
            np.iinfo(data.dtype).max if np.issubdtype(data.dtype, np.integer) else 32767
        )
        arr = arr / float(max_val)

    rms_value = safe_json_float(rms_db(arr))
    peak_value = safe_json_float(peak_db(arr))
    bands = band_levels_db(arr, samplerate=int(sr))
    band_values = {k: safe_json_float(v) for k, v in bands.items()}

    return {
        "ok": True,
        "source": {"wav_path": wav_path},
        "summary": {
            "avg_rms_db": rms_value,
            "avg_peak_db": peak_value,
            "elapsed_ms": 0.0,
        },
        "iterations": [
            {"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values}
        ],
    }


def evaluate_style_result(style_id: str, result: dict) -> dict:
    preset = STYLE_PRESETS.get(style_id)
    if preset is None:
        return {
            "fit": "unknown",
            "message": "style preset not found",
            "adjustments": [],
        }

    avg_rms_db = result.get("summary", {}).get("avg_rms_db")
    target = preset.get("target", {})
    rms_min = target.get("rms_min_db")
    rms_max = target.get("rms_max_db")
    adjustments = []
    fit = "good"
    message = "虚拟调试结果落在目标区间内"

    if avg_rms_db is None:
        fit = "bad"
        message = "没有采到有效虚拟信号"
        adjustments.append("检查虚拟后端配置或提高 amplitude")
    elif avg_rms_db < rms_min:
        fit = "warn"
        message = f"当前风格电平偏低（avg_rms_db={avg_rms_db:.1f}）"
        adjustments.append("提高输入增益或把 amplitude 增加 0.01~0.03")
    elif avg_rms_db > rms_max:
        fit = "warn"
        message = f"当前风格电平偏高（avg_rms_db={avg_rms_db:.1f}）"
        adjustments.append("降低输入增益或把 amplitude 降低 0.01~0.03")

    tuning = preset.get("tuning", {})
    adjustments.extend(
        [
            f"建议增益: +{tuning.get('gain_db', 0)}dB",
            f"建议 EQ: {tuning.get('eq', '-')}",
            f"建议压缩: {tuning.get('compressor', '-')}",
            f"建议降噪: {tuning.get('noise_control', '-')}",
        ]
    )
    return {"fit": fit, "message": message, "adjustments": adjustments}


def evaluate_mic_projection(style_id: str, projected: dict) -> dict:
    target = target_center_db(style_id)
    avg_rms = projected.get("avg_rms_db")
    if target is None or avg_rms is None:
        return {
            "fit": "warn",
            "score": 50.0,
            "adjustments": ["目标或特征缺失"],
            "target": {"center_db": target},
        }
    err = abs(float(target) - float(avg_rms))
    score = max(0.0, 100.0 - err * 6.0)
    fit = "good" if score >= 80 else ("warn" if score >= 40 else "bad")
    adjustments = []
    if fit != "good":
        adjustments.append("根据偏差调整输入增益与压缩参数")
    return {
        "fit": fit,
        "score": round(score, 2),
        "adjustments": adjustments,
        "target": {"center_db": target},
    }


def project_mic_features(result: dict, profile: dict) -> dict:
    summary = result.get("summary", {}) if isinstance(result, dict) else {}
    avg_rms = summary.get("avg_rms_db")
    avg_peak = summary.get("avg_peak_db")
    gain = float(profile.get("gain_db", 0.0))
    projected_rms = None if avg_rms is None else float(avg_rms) + gain * 0.7
    projected_peak = None if avg_peak is None else float(avg_peak) + gain * 0.4
    dynamic_span = None
    if projected_rms is not None and projected_peak is not None:
        dynamic_span = projected_peak - projected_rms
    return {
        "avg_rms_db": projected_rms,
        "avg_peak_db": projected_peak,
        "dynamic_span_db": dynamic_span,
        "presence_delta_db": float(profile.get("eq_presence_db", 0.0)),
        "warmth_delta_db": float(profile.get("eq_low_db", 0.0)),
    }


def next_mic_profile(profile: dict, style_id: str, projected: dict) -> dict:
    out = dict(profile)
    target = target_center_db(style_id)
    avg_rms = projected.get("avg_rms_db")
    if target is not None and avg_rms is not None:
        err = float(target) - float(avg_rms)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + max(-2.0, min(2.0, err * 0.4))

    dyn = projected.get("dynamic_span_db")
    if dyn is not None:
        dyn = float(dyn)
        if dyn > 20:
            out["compressor_ratio"] = float(out.get("compressor_ratio", 2.0)) + 0.3
            out["compressor_threshold_db"] = (
                float(out.get("compressor_threshold_db", -18.0)) - 0.8
            )
        elif dyn < 8:
            out["compressor_ratio"] = float(out.get("compressor_ratio", 2.0)) - 0.2

    out["eq_presence_db"] = max(-6.0, min(6.0, float(out.get("eq_presence_db", 0.0))))
    out["eq_low_db"] = max(-6.0, min(6.0, float(out.get("eq_low_db", 0.0))))
    out["compressor_ratio"] = max(
        1.0, min(8.0, float(out.get("compressor_ratio", 2.0)))
    )
    out["compressor_threshold_db"] = max(
        -40.0, min(-4.0, float(out.get("compressor_threshold_db", -18.0)))
    )
    out["gain_db"] = max(-20.0, min(20.0, float(out.get("gain_db", 0.0))))
    return out


def make_ab_judge_result(
    *,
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
    return tuning_llm.make_ab_judge_result(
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
