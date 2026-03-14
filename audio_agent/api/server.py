import asyncio
import time
import uuid
from typing import Any
import logging

import numpy as np
from scipy.io import wavfile  # type: ignore[import-untyped]

from fastapi import FastAPI
from fastapi import WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pathlib import Path
import os
import json
import urllib.request
import urllib.error
from audio_agent.analysis.dynamics import peak_db, rms_db
from audio_agent.analysis.metrics import band_levels_db
from audio_agent.app import create_application
from audio_agent.api import events as api_events

app = FastAPI(title="Audio Agent API")
logger = logging.getLogger("audio_agent.api.server")

from audio_agent.api import audio_tune

app.include_router(audio_tune.router, prefix="/api")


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
        "samplerate": _clamp_int(payload.get("samplerate", 48000), 48000, 8000, 192000),
        "channels": _clamp_int(payload.get("channels", 1), 1, 1, 2),
        "frames_per_block": _clamp_int(payload.get("frames_per_block", 4800), 4800, 256, 96000),
        "loops": _clamp_int(payload.get("loops", 5), 5, 1, 20),
    }


def _collect_stream_metrics(stream, frames_per_block: int, loops: int, samplerate: int):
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
        iterations.append({"rms_db": rms_value, "peak_db": peak_value, "bands_db": band_values})
        rms_values.append(rms_value)
        peak_values.append(peak_value)

    return iterations, rms_values, peak_values


def _build_summary(rms_values: list, peak_values: list, elapsed_ms: float) -> dict:
    finite_rms = [v for v in rms_values if v is not None]
    finite_peak = [v for v in peak_values if v is not None]
    return {
        "avg_rms_db": (_safe_json_float(np.mean(finite_rms)) if finite_rms else None),
        "avg_peak_db": (_safe_json_float(np.mean(finite_peak)) if finite_peak else None),
        "elapsed_ms": float(elapsed_ms),
    }


STYLE_PRESETS = {
    "natural_chat": {
        "name": "自然聊天",
        "description": "轻处理，优先自然和耐听。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.08, "freq": 220.0, "sweep_end": 4000.0},
        "tuning": {"gain_db": 3, "eq": "低频轻切，高中频基本保持", "compressor": "2:1 轻压缩", "noise_control": "轻度降噪"},
        "target": {"rms_min_db": -56.0, "rms_max_db": -38.0},
    },
    "clear_bright": {
        "name": "清晰通透",
        "description": "突出咬字和清晰度，适合聊天与带货。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.1, "freq": 1800.0, "sweep_end": 6000.0},
        "tuning": {"gain_db": 4, "eq": "削 200~350Hz，提 2k~4kHz", "compressor": "3:1 中等压缩", "noise_control": "中度降噪"},
        "target": {"rms_min_db": -54.0, "rms_max_db": -34.0},
    },
    "warm_close": {
        "name": "厚重贴耳",
        "description": "强调近讲感和厚度，适合陪伴类直播。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.12, "freq": 180.0, "sweep_end": 2500.0},
        "tuning": {"gain_db": 5, "eq": "补 120~220Hz，压 4kHz 以上尖锐感", "compressor": "4:1 中强压缩", "noise_control": "门限略高，收环境声"},
        "target": {"rms_min_db": -50.0, "rms_max_db": -30.0},
    },
    "radio_host": {
        "name": "直播电台感",
        "description": "稳定、贴耳、存在感强，适合主持型播报。",
        "virtual_config": {"waveform": "sweep", "amplitude": 0.11, "freq": 120.0, "sweep_end": 5000.0},
        "tuning": {"gain_db": 4, "eq": "低切 80Hz，提 1.5k~3kHz，轻压齿音", "compressor": "4:1 稳态压缩", "noise_control": "中度降噪 + 轻门限"},
        "target": {"rms_min_db": -52.0, "rms_max_db": -32.0},
    },
}

STYLE_PROMPT_HINTS: dict[str, dict[str, Any]] = {
    "natural_chat": {"keywords": ["自然", "聊天", "轻松", "日常", "