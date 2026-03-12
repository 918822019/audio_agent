import asyncio
import time
from typing import Any

import numpy as np
from scipy.io import wavfile  # type: ignore[import-untyped]

from fastapi import FastAPI
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.app import create_application
from audio_agent.api import events as api_events

app = FastAPI(title="Audio Agent API")


def _safe_json_float(value):
    val = float(value)
    return val if np.isfinite(val) else None


def _clamp_int(value, default: int, min_v: int, max_v: int) -> int:
    try:
        parsed = int(value)
    except Exception:
        parsed = default
    return max(min_v, min(max_v, parsed))


def _extract_stream_params(payload: dict) -> dict:
    return {
        "samplerate": _clamp_int(
            payload.get("samplerate", 48000),
            48000,
            8000,
            192000,
        ),
        "channels": _clamp_int(payload.get("channels", 1), 1, 1, 2),
        "frames_per_block": _clamp_int(
            payload.get("frames_per_block", 4800),
            4800,
            256,
            96000,
        ),
        "loops": _clamp_int(payload.get("loops", 5), 5, 1, 20),
    }


def _collect_stream_metrics(
    stream,
    frames_per_block: int,
    loops: int,
    samplerate: int,
):
    iterations = []
    rms_values = []
    peak_values = []

    for _ in range(loops):
        chunk = stream.read(frames_per_block)
        data = chunk[0] if isinstance(chunk, tuple) else chunk
        arr = np.asarray(data, dtype=np.float64).reshape(-1)
        rms_value = _safe_json_float(rms_db(arr))
        peak_value = _safe_json_float(peak_db(arr))
        bands = band_levels_db(arr, samplerate=samplerate)
        band_values = {k: _safe_json_float(v) for k, v in bands.items()}
        iterations.append(
            {
                "rms_db": rms_value,
                "peak_db": peak_value,
                "bands_db": band_values,
            }
        )
        rms_values.append(rms_value)
        peak_values.append(peak_value)

    return iterations, rms_values, peak_values


def _build_summary(
    rms_values: list,
    peak_values: list,
    elapsed_ms: float,
) -> dict:
    finite_rms = [v for v in rms_values if v is not None]
    finite_peak = [v for v in peak_values if v is not None]
    return {
        "avg_rms_db": (_safe_json_float(np.mean(finite_rms)) if finite_rms else None),
        "avg_peak_db": (
            _safe_json_float(np.mean(finite_peak)) if finite_peak else None
        ),
        "elapsed_ms": float(elapsed_ms),
    }


STYLE_PRESETS = {
    "natural_chat": {
        "name": "自然聊天",
        "description": "轻处理，优先自然和耐听。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.08,
            "freq": 220.0,
            "sweep_end": 4000.0,
        },
        "tuning": {
            "gain_db": 3,
            "eq": "低频轻切，高中频基本保持",
            "compressor": "2:1 轻压缩",
            "noise_control": "轻度降噪",
        },
        "target": {"rms_min_db": -56.0, "rms_max_db": -38.0},
    },
    "clear_bright": {
        "name": "清晰通透",
        "description": "突出咬字和清晰度，适合聊天与带货。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.1,
            "freq": 1800.0,
            "sweep_end": 6000.0,
        },
        "tuning": {
            "gain_db": 4,
            "eq": "削 200~350Hz，提 2k~4kHz",
            "compressor": "3:1 中等压缩",
            "noise_control": "中度降噪",
        },
        "target": {"rms_min_db": -54.0, "rms_max_db": -34.0},
    },
    "warm_close": {
        "name": "厚重贴耳",
        "description": "强调近讲感和厚度，适合陪伴类直播。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.12,
            "freq": 180.0,
            "sweep_end": 2500.0,
        },
        "tuning": {
            "gain_db": 5,
            "eq": "补 120~220Hz，压 4kHz 以上尖锐感",
            "compressor": "4:1 中强压缩",
            "noise_control": "门限略高，收环境声",
        },
        "target": {"rms_min_db": -50.0, "rms_max_db": -30.0},
    },
    "radio_host": {
        "name": "直播电台感",
        "description": "稳定、贴耳、存在感强，适合主持型播报。",
        "virtual_config": {
            "waveform": "sweep",
            "amplitude": 0.11,
            "freq": 120.0,
            "sweep_end": 5000.0,
        },
        "tuning": {
            "gain_db": 4,
            "eq": "低切 80Hz，提 1.5k~3kHz，轻压齿音",
            "compressor": "4:1 稳态压缩",
            "noise_control": "中度降噪 + 轻门限",
        },
        "target": {"rms_min_db": -52.0, "rms_max_db": -32.0},
    },
}

STYLE_PROMPT_HINTS: dict[str, dict[str, Any]] = {
    "natural_chat": {
        "keywords": [
            "自然",
            "聊天",
            "轻松",
            "日常",
            "clean",
            "natural",
            "casual",
        ],
        "weight": 1.0,
    },
    "clear_bright": {
        "keywords": [
            "清晰",
            "通透",
            "带货",
            "咬字",
            "明亮",
            "bright",
            "clear",
        ],
        "weight": 1.15,
    },
    "warm_close": {
        "keywords": [
            "温暖",
            "厚",
            "贴耳",
            "陪伴",
            "低沉",
            "warm",
            "close",
            "deep",
        ],
        "weight": 1.15,
    },
    "radio_host": {
        "keywords": [
            "电台",
            "主持",
            "播报",
            "稳定",
            "专业",
            "radio",
            "host",
            "broadcast",
        ],
        "weight": 1.2,
    },
}


def _get_style_preset(style_id: str):
    return STYLE_PRESETS.get(style_id)


def _style_from_prompt(prompt: str) -> dict:
    text = str(prompt or "").strip().lower()
    if not text:
        return {
            "style_id": "natural_chat",
            "confidence": 0.0,
            "matched": [],
            "scores": {k: 0.0 for k in STYLE_PROMPT_HINTS.keys()},
            "reason": "empty_prompt_fallback",
        }

    scores = {k: 0.0 for k in STYLE_PROMPT_HINTS.keys()}
    matched = []

    for style_id, meta in STYLE_PROMPT_HINTS.items():
        weight_val = meta.get("weight", 1.0)
        weight = float(weight_val) if isinstance(weight_val, (int, float)) else 1.0
        hits = 0
        keywords = meta.get("keywords", [])
        if not isinstance(keywords, list):
            keywords = []
        for keyword in keywords:
            if keyword and keyword in text:
                hits += 1
                matched.append(
                    {
                        "style_id": style_id,
                        "keyword": keyword,
                    }
                )
        if hits > 0:
            scores[style_id] = float(hits) * weight

    best_style = max(scores, key=lambda style_id: scores[style_id])
    sorted_scores = sorted(
        scores.items(),
        key=lambda item: item[1],
        reverse=True,
    )
    top = sorted_scores[0][1]
    second = sorted_scores[1][1] if len(sorted_scores) > 1 else 0.0
    confidence = 0.0
    if top > 0:
        confidence = min(1.0, (top - second + 1.0) / (top + 1.0))

    reason = "keyword_match"
    if top <= 0:
        best_style = "natural_chat"
        reason = "no_keyword_fallback"

    return {
        "style_id": best_style,
        "confidence": round(confidence, 3),
        "matched": matched,
        "scores": scores,
        "reason": reason,
    }


def _run_virtual_test(payload: dict) -> dict:
    from audio_agent.hardware.backends.miniaudio_virtual import (
        MiniaudioVirtualBackend,
    )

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

    params = _extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = MiniaudioVirtualBackend(
        waveform=waveform,
        amplitude=amplitude,
        freq=freq,
        sweep_end=sweep_end,
    )
    dev = backend.get_default_input()
    if dev is None:
        return {"ok": False, "error": "virtual input device not available"}

    start = time.perf_counter()
    with backend.open_input_stream(
        dev["id"],
        samplerate=samplerate,
        channels=channels,
    ) as stream:
        iterations, rms_values, peak_values = _collect_stream_metrics(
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
        "summary": _build_summary(
            rms_values=rms_values,
            peak_values=peak_values,
            elapsed_ms=elapsed_ms,
        ),
        "iterations": iterations,
    }


def _evaluate_style_result(style_id: str, result: dict) -> dict:
    preset = _get_style_preset(style_id)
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
    return {
        "fit": fit,
        "message": message,
        "adjustments": adjustments,
    }


def _record_action(name: str, params: dict):
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is not None:
            executor.execute({"name": name, "params": params})
    except Exception:
        pass


def _target_center_db(style_id: str) -> float | None:
    preset = _get_style_preset(style_id)
    if preset is None:
        return None
    target = preset.get("target", {})
    rms_min = target.get("rms_min_db")
    rms_max = target.get("rms_max_db")
    if rms_min is None or rms_max is None:
        return None
    return float(rms_min + rms_max) / 2.0


def _autotune_style_virtual(style_id: str, payload: dict) -> dict:
    preset = _get_style_preset(style_id)
    if preset is None:
        return {"ok": False, "error": f"unknown style: {style_id}"}

    max_steps = _clamp_int(payload.get("max_steps", 6), 6, 1, 12)
    apply_backend = bool(payload.get("apply_backend", False))
    current_config = dict(preset.get("virtual_config", {}))
    current_config.update(
        {
            key: payload[key]
            for key in ("waveform", "amplitude", "freq", "sweep_end")
            if key in payload
        }
    )
    target_center = _target_center_db(style_id)
    params = _extract_stream_params(payload)

    history = []
    final_preview = None
    final_evaluation = None

    for step in range(1, max_steps + 1):
        preview_payload = {**current_config, **params}
        preview = _run_virtual_test(preview_payload)
        if not preview.get("ok"):
            return preview

        evaluation = _evaluate_style_result(style_id, preview)
        avg_rms_db = preview.get("summary", {}).get("avg_rms_db")
        history.append(
            {
                "step": step,
                "config": dict(current_config),
                "summary": preview.get("summary", {}),
                "evaluation": evaluation,
            }
        )

        final_preview = preview
        final_evaluation = evaluation
        if evaluation.get("fit") == "good":
            break

        current_amp = float(current_config.get("amplitude", 0.1))
        if avg_rms_db is None or target_center is None:
            next_amp = min(1.0, current_amp + 0.02)
        else:
            gain_delta = float(target_center) - float(avg_rms_db)
            scale = float(np.power(10.0, gain_delta / 20.0))
            next_amp = max(0.01, min(1.0, current_amp * scale))

        if abs(next_amp - current_amp) < 0.002:
            break

        _record_action(
            "auto_adjust_virtual_amplitude",
            {
                "style_id": style_id,
                "step": step,
                "old_amplitude": current_amp,
                "new_amplitude": next_amp,
            },
        )
        current_config["amplitude"] = round(next_amp, 4)

    if apply_backend:
        _rebuild_controller(mode="virtual", virtual_config=current_config)
        _record_action(
            "apply_virtual_style_backend",
            {
                "style_id": style_id,
                "virtual_config": current_config,
            },
        )

    return {
        "ok": True,
        "style": {
            "id": style_id,
            "name": preset.get("name"),
            "description": preset.get("description"),
            "tuning": preset.get("tuning"),
        },
        "final_config": current_config,
        "history": history,
        "preview": final_preview,
        "evaluation": final_evaluation,
        "applied_to_backend": apply_backend,
    }


def _resolve_mic_device(backend, request_device_id):
    if request_device_id in (None, "", "default"):
        dev = backend.get_default_input()
        if dev is None:
            return None, None, "default microphone not available"
        return (
            dev.get("id", dev.get("index")),
            dev.get("name", "default input"),
            None,
        )

    if isinstance(request_device_id, str) and request_device_id.strip().isdigit():
        request_device_id = int(request_device_id.strip())
    info = backend.get_device_info(request_device_id)
    return request_device_id, info.get("name", str(request_device_id)), None


def _run_mic_test(payload: dict) -> dict:
    from audio_agent.hardware.backends.sounddevice_backend import (
        SoundDeviceBackend,
    )

    params = _extract_stream_params(payload)
    samplerate = params["samplerate"]
    channels = params["channels"]
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    backend = SoundDeviceBackend()
    request_device_id = payload.get("device_id", None)
    device_id, device_name, err = _resolve_mic_device(
        backend,
        request_device_id,
    )
    if err is not None:
        return {"ok": False, "error": err}

    start = time.perf_counter()
    with backend.open_input_stream(
        device_id,
        samplerate=samplerate,
        channels=channels,
    ) as stream:
        iterations, rms_values, peak_values = _collect_stream_metrics(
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
        "summary": _build_summary(
            rms_values=rms_values,
            peak_values=peak_values,
            elapsed_ms=elapsed_ms,
        ),
        "iterations": iterations,
    }


def _run_wav_mic_test(payload: dict) -> dict:
    wav_path = str(payload.get("wav_path", "")).strip()
    if not wav_path:
        return {"ok": False, "error": "wav_path is required"}

    path_obj = Path(wav_path).expanduser()
    if not path_obj.exists() or not path_obj.is_file():
        return {
            "ok": False,
            "error": f"wav file not found: {wav_path}",
        }

    try:
        samplerate, data = wavfile.read(str(path_obj))
    except Exception as exc:
        return {"ok": False, "error": f"failed to read wav: {exc}"}

    if samplerate <= 0:
        return {"ok": False, "error": "invalid wav samplerate"}

    arr = np.asarray(data)
    if arr.size == 0:
        return {"ok": False, "error": "wav has no audio samples"}

    if np.issubdtype(arr.dtype, np.integer):
        max_int = np.iinfo(arr.dtype).max
        arr = arr.astype(np.float64) / float(max_int)
    else:
        arr = arr.astype(np.float64)

    if arr.ndim > 1:
        arr = np.mean(arr, axis=1)
    arr = np.asarray(arr, dtype=np.float64).reshape(-1)

    params = _extract_stream_params(payload)
    frames_per_block = params["frames_per_block"]
    loops = params["loops"]

    total = arr.shape[0]
    iterations = []
    rms_values = []
    peak_values = []

    start_time = time.perf_counter()
    for i in range(loops):
        start = (i * frames_per_block) % total
        end = start + frames_per_block
        if end <= total:
            chunk = arr[start:end]
        else:
            part1 = arr[start:total]
            part2 = arr[: (end - total)]
            chunk = np.concatenate([part1, part2])

        rms_value = _safe_json_float(rms_db(chunk))
        peak_value = _safe_json_float(peak_db(chunk))
        bands = band_levels_db(chunk, samplerate=samplerate)
        band_values = {k: _safe_json_float(v) for k, v in bands.items()}

        iterations.append(
            {
                "rms_db": rms_value,
                "peak_db": peak_value,
                "bands_db": band_values,
            }
        )
        rms_values.append(rms_value)
        peak_values.append(peak_value)

    elapsed_ms = (time.perf_counter() - start_time) * 1000.0
    return {
        "ok": True,
        "device": {
            "id": "wav_file",
            "name": path_obj.name,
        },
        "config": {
            "samplerate": int(samplerate),
            "channels": 1,
            "frames_per_block": frames_per_block,
            "loops": loops,
            "wav_path": str(path_obj),
        },
        "summary": _build_summary(
            rms_values=rms_values,
            peak_values=peak_values,
            elapsed_ms=elapsed_ms,
        ),
        "iterations": iterations,
    }


def _level_check(avg_rms_db):
    if avg_rms_db is None:
        return {
            "name": "mic_level",
            "ok": False,
            "level": "fail",
            "message": "未检测到有效电平，请检查麦克风或权限",
        }
    if avg_rms_db >= -55:
        return {
            "name": "mic_level",
            "ok": True,
            "level": "pass",
            "message": f"麦克风电平正常（avg_rms_db={avg_rms_db:.1f}）",
        }
    if avg_rms_db >= -70:
        return {
            "name": "mic_level",
            "ok": True,
            "level": "warn",
            "message": (
                f"麦克风电平偏低（avg_rms_db={avg_rms_db:.1f}），建议增益+5~10dB"
            ),
        }

    return {
        "name": "mic_level",
        "ok": False,
        "level": "fail",
        "message": f"麦克风电平过低（avg_rms_db={avg_rms_db:.1f}），建议排查输入源",
    }


def _default_mic_profile() -> dict:
    return {
        "gain_db": 0.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "noise_reduction": 0.2,
        "gate_db": -60.0,
    }


def _normalize_mic_profile(profile: dict | None) -> dict:
    base = _default_mic_profile()
    incoming = profile or {}
    base["gain_db"] = float(incoming.get("gain_db", base["gain_db"]))
    base["eq_low_db"] = float(incoming.get("eq_low_db", base["eq_low_db"]))
    base["eq_presence_db"] = float(
        incoming.get("eq_presence_db", base["eq_presence_db"])
    )
    base["compressor_ratio"] = float(
        incoming.get("compressor_ratio", base["compressor_ratio"])
    )
    base["compressor_threshold_db"] = float(
        incoming.get(
            "compressor_threshold_db",
            base["compressor_threshold_db"],
        )
    )
    base["noise_reduction"] = float(
        incoming.get("noise_reduction", base["noise_reduction"])
    )
    base["gate_db"] = float(incoming.get("gate_db", base["gate_db"]))

    base["gain_db"] = max(-12.0, min(20.0, base["gain_db"]))
    base["eq_low_db"] = max(-6.0, min(6.0, base["eq_low_db"]))
    base["eq_presence_db"] = max(-6.0, min(6.0, base["eq_presence_db"]))
    base["compressor_ratio"] = max(1.0, min(8.0, base["compressor_ratio"]))
    base["compressor_threshold_db"] = max(
        -40.0,
        min(-4.0, base["compressor_threshold_db"]),
    )
    base["noise_reduction"] = max(0.0, min(1.0, base["noise_reduction"]))
    base["gate_db"] = max(-80.0, min(-20.0, base["gate_db"]))
    return base


def _average_bands(iterations: list) -> dict:
    bucket: dict[str, list[float]] = {}
    for item in iterations:
        bands = item.get("bands_db", {}) if isinstance(item, dict) else {}
        if not isinstance(bands, dict):
            continue
        for key, value in bands.items():
            if value is None:
                continue
            bucket.setdefault(key, []).append(float(value))

    out = {}
    for key, values in bucket.items():
        out[key] = _safe_json_float(np.mean(values)) if values else None
    return out


def _mic_features(mic_result: dict) -> dict:
    summary = mic_result.get("summary", {}) if isinstance(mic_result, dict) else {}
    iterations = (
        mic_result.get("iterations", []) if isinstance(mic_result, dict) else []
    )
    avg_rms_db = summary.get("avg_rms_db")
    avg_peak_db = summary.get("avg_peak_db")
    bands = _average_bands(iterations)

    dynamic_span_db = None
    if avg_peak_db is not None and avg_rms_db is not None:
        dynamic_span_db = _safe_json_float(float(avg_peak_db) - float(avg_rms_db))

    return {
        "avg_rms_db": avg_rms_db,
        "avg_peak_db": avg_peak_db,
        "dynamic_span_db": dynamic_span_db,
        "bands_db": bands,
    }


def _mic_style_target(style_id: str) -> dict:
    preset = _get_style_preset(style_id) or {}
    target = preset.get("target", {}) if isinstance(preset, dict) else {}
    rms_min = float(target.get("rms_min_db", -56.0))
    rms_max = float(target.get("rms_max_db", -38.0))

    defaults = {
        "natural_chat": {"dynamic": 16.0, "presence": 0.0, "warmth": 0.0},
        "clear_bright": {"dynamic": 14.0, "presence": 3.0, "warmth": -1.0},
        "warm_close": {"dynamic": 12.0, "presence": -1.0, "warmth": 3.0},
        "radio_host": {"dynamic": 10.0, "presence": 2.0, "warmth": 1.0},
    }
    profile = defaults.get(style_id, defaults["natural_chat"])
    return {
        "rms_center": (rms_min + rms_max) / 2.0,
        "rms_min": rms_min,
        "rms_max": rms_max,
        "dynamic": float(profile["dynamic"]),
        "presence": float(profile["presence"]),
        "warmth": float(profile["warmth"]),
    }


def _project_mic_features(raw: dict, profile: dict) -> dict:
    avg_rms_db = raw.get("avg_rms_db")
    avg_peak_db = raw.get("avg_peak_db")
    bands = dict(raw.get("bands_db", {}))

    gain_db = float(profile.get("gain_db", 0.0))
    eq_low_db = float(profile.get("eq_low_db", 0.0))
    eq_presence_db = float(profile.get("eq_presence_db", 0.0))
    comp_ratio = float(profile.get("compressor_ratio", 2.0))
    noise_reduction = float(profile.get("noise_reduction", 0.2))

    projected_rms = None
    if avg_rms_db is not None:
        projected_rms = float(avg_rms_db) + gain_db - (noise_reduction * 2.0)

    projected_peak = None
    if avg_peak_db is not None:
        projected_peak = (
            float(avg_peak_db) + gain_db - (max(0.0, comp_ratio - 1.0) * 1.4)
        )

    projected_dynamic = None
    if projected_peak is not None and projected_rms is not None:
        projected_dynamic = projected_peak - projected_rms

    low_key = "30-150Hz"
    mid_key = "150-500Hz"
    high_key = "500-5000Hz"

    low = bands.get(low_key)
    mid = bands.get(mid_key)
    high = bands.get(high_key)

    if low is not None:
        bands[low_key] = float(low) + eq_low_db - (noise_reduction * 0.3)
    if mid is not None:
        bands[mid_key] = float(mid) - (noise_reduction * 0.2)
    if high is not None:
        bands[high_key] = float(high) + eq_presence_db - (noise_reduction * 0.6)

    presence_delta = None
    warmth_delta = None
    low_v = bands.get(low_key)
    mid_v = bands.get(mid_key)
    high_v = bands.get(high_key)
    if high_v is not None and mid_v is not None:
        presence_delta = float(high_v) - float(mid_v)
    if low_v is not None and mid_v is not None:
        warmth_delta = float(low_v) - float(mid_v)

    return {
        "avg_rms_db": (
            _safe_json_float(projected_rms) if projected_rms is not None else None
        ),
        "avg_peak_db": (
            _safe_json_float(projected_peak) if projected_peak is not None else None
        ),
        "dynamic_span_db": (
            _safe_json_float(projected_dynamic)
            if projected_dynamic is not None
            else None
        ),
        "presence_delta_db": (
            _safe_json_float(presence_delta) if presence_delta is not None else None
        ),
        "warmth_delta_db": (
            _safe_json_float(warmth_delta) if warmth_delta is not None else None
        ),
        "bands_db": bands,
    }


def _evaluate_mic_projection(style_id: str, projected: dict) -> dict:
    target = _mic_style_target(style_id)
    fit = "good"
    score = 100
    adjustments = []

    rms = projected.get("avg_rms_db")
    if rms is None:
        fit = "bad"
        score -= 50
        adjustments.append("未获得有效电平，检查麦克风权限/连接")
    else:
        if rms < target["rms_min"]:
            fit = "warn"
            score -= 20
            adjustments.append("建议提升增益（gain）")
        elif rms > target["rms_max"]:
            fit = "warn"
            score -= 20
            adjustments.append("建议降低增益或加强压缩")

    dyn = projected.get("dynamic_span_db")
    if dyn is not None:
        gap = abs(float(dyn) - float(target["dynamic"]))
        if gap > 8.0:
            fit = "warn" if fit == "good" else fit
            score -= 15
            adjustments.append("建议调整 compressor ratio / threshold")

    presence = projected.get("presence_delta_db")
    if presence is not None:
        if abs(float(presence) - float(target["presence"])) > 4.0:
            fit = "warn" if fit == "good" else fit
            score -= 10
            adjustments.append("建议调整高频 presence EQ")

    warmth = projected.get("warmth_delta_db")
    if warmth is not None:
        if abs(float(warmth) - float(target["warmth"])) > 4.0:
            fit = "warn" if fit == "good" else fit
            score -= 10
            adjustments.append("建议调整低频低中频 EQ")

    if score < 55:
        fit = "bad"

    return {
        "fit": fit,
        "score": max(0, min(100, score)),
        "message": "真实麦克风自动调音评估完成",
        "adjustments": adjustments,
        "target": target,
    }


def _step_mic_profile(profile: dict, projected: dict, style_id: str) -> dict:
    target = _mic_style_target(style_id)
    new_profile = dict(profile)

    rms = projected.get("avg_rms_db")
    if rms is not None:
        if rms < target["rms_min"]:
            new_profile["gain_db"] = float(new_profile["gain_db"]) + 1.5
        elif rms > target["rms_max"]:
            new_profile["gain_db"] = float(new_profile["gain_db"]) - 1.5

    dyn = projected.get("dynamic_span_db")
    if dyn is not None:
        if dyn > target["dynamic"] + 2.0:
            new_profile["compressor_ratio"] = (
                float(new_profile["compressor_ratio"]) + 0.4
            )
            new_profile["compressor_threshold_db"] = (
                float(new_profile["compressor_threshold_db"]) - 1.0
            )
        elif dyn < target["dynamic"] - 2.0:
            new_profile["compressor_ratio"] = (
                float(new_profile["compressor_ratio"]) - 0.3
            )

    presence = projected.get("presence_delta_db")
    if presence is not None:
        delta = float(target["presence"]) - float(presence)
        if delta > 1.0:
            new_profile["eq_presence_db"] = float(new_profile["eq_presence_db"]) + 0.8
        elif delta < -1.0:
            new_profile["eq_presence_db"] = float(new_profile["eq_presence_db"]) - 0.8

    warmth = projected.get("warmth_delta_db")
    if warmth is not None:
        delta = float(target["warmth"]) - float(warmth)
        if delta > 1.0:
            new_profile["eq_low_db"] = float(new_profile["eq_low_db"]) + 0.8
        elif delta < -1.0:
            new_profile["eq_low_db"] = float(new_profile["eq_low_db"]) - 0.8

    raw_high = projected.get("bands_db", {}).get("500-5000Hz")
    if raw_high is not None and raw_high > -35.0:
        new_profile["noise_reduction"] = float(new_profile["noise_reduction"]) + 0.08
    elif raw_high is not None and raw_high < -58.0:
        new_profile["noise_reduction"] = float(new_profile["noise_reduction"]) - 0.05

    return _normalize_mic_profile(new_profile)


def _autotune_real_mic(
    style_id: str,
    payload: dict,
    measure_fn=_run_mic_test,
) -> dict:
    preset = _get_style_preset(style_id)
    if preset is None:
        return {"ok": False, "error": f"unknown style: {style_id}"}

    max_steps = _clamp_int(payload.get("max_steps", 4), 4, 1, 8)
    apply_profile = bool(payload.get("apply_profile", True))
    profile = _normalize_mic_profile(
        payload.get("tuning_profile") or _state.get("mic_tuning_profile")
    )

    history = []
    final_eval = None
    final_raw = None
    final_projected = None

    for step in range(1, max_steps + 1):
        mic_result = measure_fn(payload)
        if not mic_result.get("ok"):
            return mic_result

        raw_features = _mic_features(mic_result)
        projected = _project_mic_features(raw_features, profile)
        evaluation = _evaluate_mic_projection(style_id, projected)

        history.append(
            {
                "step": step,
                "profile": dict(profile),
                "raw": raw_features,
                "projected": projected,
                "evaluation": evaluation,
            }
        )

        final_eval = evaluation
        final_raw = raw_features
        final_projected = projected

        if evaluation.get("fit") == "good":
            break

        next_profile = _step_mic_profile(profile, projected, style_id)
        if next_profile == profile:
            break

        _record_action(
            "auto_adjust_mic_profile",
            {
                "style_id": style_id,
                "step": step,
                "old_profile": profile,
                "new_profile": next_profile,
            },
        )
        profile = next_profile

    if apply_profile:
        _state["mic_tuning_profile"] = profile
        _record_action(
            "apply_mic_tuning_profile",
            {
                "style_id": style_id,
                "profile": profile,
            },
        )

    return {
        "ok": True,
        "style": {
            "id": style_id,
            "name": preset.get("name"),
            "description": preset.get("description"),
        },
        "tuning_profile": profile,
        "history": history,
        "raw_features": final_raw,
        "projected_features": final_projected,
        "evaluation": final_eval,
        "applied_profile": apply_profile,
        "note": (
            "当前为软件参数闭环：基于真实麦克风采样评估并联动"
            "增益/EQ/压缩/降噪配置，便于后续应用到直播链路。"
        ),
    }


# 允许前端在本地开发时访问
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

controller = create_application(action_notifier=api_events.notify)
_state: dict[str, Any] = {
    "status": "stopped",
    "backend_mode": "auto",
    "mic_tuning_profile": _default_mic_profile(),
    "backend_config": {
        "virtual": {
            "waveform": "sine",
            "amplitude": 0.1,
            "freq": 1000.0,
            "sweep_end": 8000.0,
        }
    },
}


def _normalize_virtual_config(config: dict | None) -> dict:
    base = dict(_state.get("backend_config", {}).get("virtual", {}))
    incoming = config or {}
    if "waveform" in incoming:
        waveform = str(incoming.get("waveform", "sine")).strip().lower()
        if waveform in {"sine", "noise", "sweep"}:
            base["waveform"] = waveform
    if "amplitude" in incoming:
        amp = float(incoming.get("amplitude", base.get("amplitude", 0.1)))
        base["amplitude"] = max(0.0, min(1.0, amp))
    if "freq" in incoming:
        freq = float(incoming.get("freq", base.get("freq", 1000.0)))
        base["freq"] = freq if freq > 0 else 1000.0
    if "sweep_end" in incoming:
        sweep_end = float(incoming.get("sweep_end", base.get("sweep_end", 8000.0)))
        base["sweep_end"] = sweep_end if sweep_end > 0 else 8000.0
    return base


def _rebuild_controller(mode: str, virtual_config: dict | None = None):
    global controller

    should_restart = _state.get("status") == "running"
    try:
        controller.stop()
    except Exception:
        pass

    if mode == "virtual":
        from audio_agent.hardware.backends.miniaudio_virtual import (
            MiniaudioVirtualBackend,
        )

        merged_config = _normalize_virtual_config(virtual_config)
        hardware = MiniaudioVirtualBackend(**merged_config)
        controller = create_application(
            hardware=hardware,
            action_notifier=api_events.notify,
        )
        _state["backend_config"]["virtual"] = merged_config
    else:
        controller = create_application(action_notifier=api_events.notify)

    _state["backend_mode"] = mode
    if should_restart:
        controller.start()
        _state["status"] = "running"


# 挂载前端静态文件：向上查找最近的 `frontend` 目录并挂载到根路径
frontend_dir = None
try:
    current = Path(__file__).resolve()
    for parent in current.parents:
        candidate = parent / "frontend"
        if candidate.exists() and candidate.is_dir():
            frontend_dir = candidate
            break
except Exception:
    frontend_dir = None

if frontend_dir is not None:
    # 将静态资源挂载到 /static，避免覆盖 API 路径
    app.mount(
        "/static",
        StaticFiles(directory=str(frontend_dir), html=True),
        name="frontend",
    )

    # 根路径返回 index.html
    @app.get("/")
    async def root_index():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"ok": False, "error": "index not found"}


@app.post("/api/start")
async def start_agent():
    try:
        controller.start()
        _state["status"] = "running"
        return {"status": "running"}
    except Exception as e:
        return {"error": str(e)}


@app.post("/api/stop")
async def stop_agent():
    try:
        controller.stop()
        _state["status"] = "stopped"
        return {"status": "stopped"}
    except Exception as e:
        return {"error": str(e)}


@app.get("/api/status")
async def status():
    return {"status": _state.get("status", "unknown")}


@app.get("/api/health")
async def health():
    return {"ok": True}


@app.get("/api/backend")
async def backend_state():
    try:
        hw = getattr(controller, "hardware", None)
        backend_class = None
        if hw is not None:
            backend_class = f"{type(hw).__module__}.{type(hw).__name__}"
        return {
            "ok": True,
            "mode": _state.get("backend_mode", "auto"),
            "status": _state.get("status", "stopped"),
            "backend_class": backend_class,
            "virtual_config": _state.get("backend_config", {}).get(
                "virtual",
                {},
            ),
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/styles")
async def style_presets():
    try:
        items = []
        for style_id, preset in STYLE_PRESETS.items():
            items.append(
                {
                    "id": style_id,
                    "name": preset.get("name"),
                    "description": preset.get("description"),
                    "virtual_config": preset.get("virtual_config"),
                    "tuning": preset.get("tuning"),
                }
            )
        return {"ok": True, "styles": items}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/backend/select")
async def backend_select(payload: dict | None = None):
    body = payload or {}
    mode = str(body.get("mode", "auto")).strip().lower()
    if mode not in {"auto", "virtual"}:
        return {
            "ok": False,
            "error": "mode must be one of: auto, virtual",
        }
    try:
        virtual_config = body.get("virtual_config", None)
        _rebuild_controller(mode=mode, virtual_config=virtual_config)
        return await backend_state()
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/hardware")
async def hardware_info():
    # 返回更详细的诊断信息，帮助定位 probe 失败的原因
    try:
        backend = getattr(controller, "hardware", None)
        decision = getattr(controller, "decision", None)

        diag = {
            "backend_present": backend is not None,
            "backend_class": None,
            "backend_probe_cached": None,
            "decision_hw_info": None,
            "probe_via_controller": None,
        }

        if backend is not None:
            try:
                diag["backend_class"] = (
                    f"{type(backend).__module__}.{type(backend).__name__}"
                )
            except Exception:
                diag["backend_class"] = str(type(backend))
            try:
                diag["backend_probe_cached"] = getattr(
                    backend,
                    "probe_info",
                    None,
                )
            except Exception as e:
                diag["backend_probe_cached"] = {"error": str(e)}

        if decision is not None:
            try:
                diag["decision_hw_info"] = getattr(decision, "hw_info", None)
            except Exception as e:
                diag["decision_hw_info"] = {"error": str(e)}

        try:
            diag["probe_via_controller"] = (
                controller.probe_info() if hasattr(controller, "probe_info") else None
            )
        except Exception as e:
            diag["probe_via_controller"] = {"error": str(e)}

        # 向后兼容：同时返回简洁的 `hardware` 字段（如果能获取到 probe 数据）
        hardware_brief = (
            diag.get("probe_via_controller") or diag.get("backend_probe_cached") or None
        )
        return {"ok": True, "hardware": hardware_brief, "diagnostic": diag}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/hardware/virtual_test")
async def hardware_virtual_test(payload: dict | None = None):
    payload = payload or {}
    try:
        return _run_virtual_test(payload)
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/styles/virtual_preview")
async def style_virtual_preview(payload: dict | None = None):
    body = payload or {}
    style_id = str(body.get("style_id", "")).strip()
    preset = _get_style_preset(style_id)
    if preset is None:
        return {"ok": False, "error": f"unknown style: {style_id}"}

    try:
        preview_payload = {
            **preset.get("virtual_config", {}),
            **_extract_stream_params(body),
        }
        preview = _run_virtual_test(preview_payload)
        if not preview.get("ok"):
            return preview

        evaluation = _evaluate_style_result(style_id, preview)
        if body.get("apply_backend", False):
            _rebuild_controller(
                mode="virtual",
                virtual_config=preset.get("virtual_config", {}),
            )

        return {
            "ok": True,
            "style": {
                "id": style_id,
                "name": preset.get("name"),
                "description": preset.get("description"),
                "tuning": preset.get("tuning"),
            },
            "preview": preview,
            "evaluation": evaluation,
            "applied_to_backend": bool(body.get("apply_backend", False)),
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/styles/auto_tune")
async def style_auto_tune(payload: dict | None = None):
    body = payload or {}
    style_id = body.get("style_id") or "natural_chat"
    return _autotune_style_virtual(style_id, body)


@app.post("/api/styles/auto_tune_by_prompt")
async def style_auto_tune_by_prompt(payload: dict | None = None):
    body = payload or {}
    prompt = str(body.get("prompt", "")).strip()
    parsed = _style_from_prompt(prompt)

    tune_payload = dict(body)
    tune_payload["style_id"] = parsed["style_id"]
    result = _autotune_style_virtual(parsed["style_id"], tune_payload)
    if not result.get("ok"):
        return result

    result["prompt"] = {
        "text": prompt,
        "parsed_style_id": parsed["style_id"],
        "confidence": parsed["confidence"],
        "reason": parsed["reason"],
        "matched": parsed["matched"],
        "scores": parsed["scores"],
    }
    return result


@app.post("/api/hardware/mic_test")
async def hardware_mic_test(payload: dict | None = None):
    payload = payload or {}
    try:
        return _run_mic_test(payload)
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/hardware/mic_profile")
async def hardware_mic_profile():
    return {
        "ok": True,
        "profile": _state.get("mic_tuning_profile", _default_mic_profile()),
    }


@app.post("/api/hardware/mic_auto_tune")
async def hardware_mic_auto_tune(payload: dict | None = None):
    body = payload or {}
    style_id = body.get("style_id") or "natural_chat"
    try:
        return _autotune_real_mic(style_id, body)
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/hardware/mic_auto_tune_by_prompt")
async def hardware_mic_auto_tune_by_prompt(payload: dict | None = None):
    body = payload or {}
    prompt = str(body.get("prompt", "")).strip()
    parsed = _style_from_prompt(prompt)

    tune_payload = dict(body)
    tune_payload["style_id"] = parsed["style_id"]
    try:
        result = _autotune_real_mic(parsed["style_id"], tune_payload)
    except Exception as e:
        return {"ok": False, "error": str(e)}

    if not result.get("ok"):
        return result

    result["prompt"] = {
        "text": prompt,
        "parsed_style_id": parsed["style_id"],
        "confidence": parsed["confidence"],
        "reason": parsed["reason"],
        "matched": parsed["matched"],
        "scores": parsed["scores"],
    }
    return result


@app.post("/api/hardware/mic_auto_tune_from_wav")
async def hardware_mic_auto_tune_from_wav(payload: dict | None = None):
    body = payload or {}
    style_id = body.get("style_id") or "natural_chat"
    try:
        return _autotune_real_mic(
            style_id,
            body,
            measure_fn=_run_wav_mic_test,
        )
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/hardware/mic_auto_tune_from_wav_by_prompt")
async def hardware_mic_auto_tune_from_wav_by_prompt(
    payload: dict | None = None,
):
    body = payload or {}
    prompt = str(body.get("prompt", "")).strip()
    parsed = _style_from_prompt(prompt)
    tune_payload = dict(body)
    tune_payload["style_id"] = parsed["style_id"]

    try:
        result = _autotune_real_mic(
            parsed["style_id"],
            tune_payload,
            measure_fn=_run_wav_mic_test,
        )
    except Exception as e:
        return {"ok": False, "error": str(e)}

    if not result.get("ok"):
        return result

    result["prompt"] = {
        "text": prompt,
        "parsed_style_id": parsed["style_id"],
        "confidence": parsed["confidence"],
        "reason": parsed["reason"],
        "matched": parsed["matched"],
        "scores": parsed["scores"],
    }
    return result


@app.post("/api/hardware/preflight")
async def hardware_preflight(payload: dict | None = None):
    body = payload or {}
    checks = []
    advice = []
    try:
        mode = _state.get("backend_mode", "auto")
        backend_ok = mode != "virtual"
        checks.append(
            {
                "name": "backend_mode",
                "ok": backend_ok,
                "level": "pass" if backend_ok else "warn",
                "message": (
                    "当前为真实硬件模式"
                    if backend_ok
                    else "当前是 virtual 模式，开播前建议切回 auto"
                ),
            }
        )
        if not backend_ok:
            advice.append("切换到 auto 模式后再开播")

        probe = controller.probe_info() if hasattr(controller, "probe_info") else {}
        devices = probe.get("devices", []) if isinstance(probe, dict) else []
        input_devices = [d for d in devices if (d.get("max_input_channels") or 0) > 0]
        has_input = len(input_devices) > 0
        checks.append(
            {
                "name": "input_device",
                "ok": has_input,
                "level": "pass" if has_input else "fail",
                "message": (
                    f"检测到 {len(input_devices)} 个可用输入设备"
                    if has_input
                    else "未检测到输入设备"
                ),
            }
        )
        if not has_input:
            advice.append("检查声卡连接、系统输入设备、驱动")

        mic_result = _run_mic_test(body)
        if not mic_result.get("ok"):
            checks.append(
                {
                    "name": "mic_capture",
                    "ok": False,
                    "level": "fail",
                    "message": (
                        "麦克风采样失败：" f"{mic_result.get('error', 'unknown')}"
                    ),
                }
            )
            advice.append("确认系统麦克风权限并关闭独占占用应用")
            return {
                "ok": True,
                "ready": False,
                "checks": checks,
                "advice": advice,
                "mic_test": mic_result,
            }

        checks.append(
            {
                "name": "mic_capture",
                "ok": True,
                "level": "pass",
                "message": "麦克风采样成功",
            }
        )

        level_check = _level_check(mic_result.get("summary", {}).get("avg_rms_db"))
        checks.append(level_check)
        if level_check["level"] != "pass":
            advice.append(level_check["message"])

        ready = all(c.get("ok") for c in checks)
        return {
            "ok": True,
            "ready": ready,
            "checks": checks,
            "advice": advice,
            "mic_test": mic_result,
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/logs")
async def get_logs(limit: int = 200):
    try:
        if hasattr(controller, "get_logs"):
            return {"ok": True, "logs": controller.get_logs(limit)}
        return {"ok": False, "error": "logs not available"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/logs/clear")
async def clear_logs():
    try:
        if hasattr(controller, "clear_logs"):
            controller.clear_logs()
            return {"ok": True}
        return {"ok": False, "error": "clear not available"}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/decision/capabilities")
async def decision_capabilities():
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        return {
            "ok": True,
            "capabilities": getattr(decision, "capabilities", None),
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/decision/hw_info")
async def decision_hw_info():
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        return {"ok": True, "hw_info": getattr(decision, "hw_info", None)}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.get("/api/decision/actions")
async def decision_actions():
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        executor = getattr(decision, "executor", None)
        if executor is None:
            return {"ok": False, "error": "executor not available"}
        actions = []
        for a in getattr(executor, "history", []):
            try:
                actions.append({"name": a.name, "params": a.params})
            except Exception:
                actions.append({"repr": str(a)})
        return {"ok": True, "actions": actions}
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.post("/api/decision/execute")
async def decision_execute(action: dict):
    try:
        decision = getattr(controller, "decision", None)
        if decision is None:
            return {"ok": False, "error": "decision not available"}
        executor = getattr(decision, "executor", None)
        if executor is None:
            return {"ok": False, "error": "executor not available"}
        res = executor.execute(action)
        return {
            "ok": True,
            "result": {
                "name": getattr(res, "name", None),
                "params": getattr(res, "params", None),
            },
        }
    except Exception as e:
        return {"ok": False, "error": str(e)}


@app.websocket("/ws/agent")
async def ws_agent(websocket: WebSocket):
    await websocket.accept()
    await api_events.register(websocket)
    try:
        while True:
            try:
                # keep connection alive; ignore client messages
                await websocket.receive_text()
            except WebSocketDisconnect:
                break
            except Exception:
                # ignore non-disconnect exceptions and continue
                await asyncio.sleep(0.1)
    finally:
        await api_events.unregister(websocket)
