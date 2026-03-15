import time
import uuid
import os
from pathlib import Path
from typing import Any

from audio_agent.app import create_application

# 仅保留轻量状态与依赖装配；业务编排下沉到 services
controller = create_application(action_notifier=None)

STYLE_PRESETS = {
    "natural_chat": {
        "name": "自然聊天",
        "description": "轻处理，优先自然和耐听。",
        "virtual_config": {"waveform": "sine", "amplitude": 0.08, "freq": 220.0, "sweep_end": 4000.0},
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
        "virtual_config": {"waveform": "sine", "amplitude": 0.1, "freq": 1800.0, "sweep_end": 6000.0},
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
        "virtual_config": {"waveform": "sine", "amplitude": 0.12, "freq": 180.0, "sweep_end": 2500.0},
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
        "virtual_config": {"waveform": "sweep", "amplitude": 0.11, "freq": 120.0, "sweep_end": 5000.0},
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
        "keywords": ["自然", "聊天", "轻松", "日常", "clean", "natural", "casual"],
        "weight": 1.0,
    },
    "clear_bright": {
        "keywords": ["清晰", "通透", "带货", "咬字", "明亮", "bright", "clear"],
        "weight": 1.15,
    },
    "warm_close": {
        "keywords": [
            "温暖",
            "厚",
            "贴耳",
            "御姐",
            "御姐音",
            "磁性",
            "陪伴",
            "低沉",
            "warm",
            "close",
            "deep",
        ],
        "weight": 1.15,
    },
    "radio_host": {
        "keywords": ["电台", "主持", "播报", "主播", "稳定", "专业", "radio", "host", "broadcast"],
        "weight": 1.2,
    },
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


_state: dict[str, Any] = {
    "status": "stopped",
    "backend_mode": "auto",
    "mic_tuning_profile": _default_mic_profile(),
    "backend_config": {"virtual": {"waveform": "sine", "amplitude": 0.1, "freq": 1000.0, "sweep_end": 8000.0}},
    "live_control": {"running": False, "style_id": "natural_chat", "interval": 2.0},
}


def _err(code: str, message: str, *, request_id: str | None = None, trace_id: str | None = None, **extra: Any) -> dict:
    body: dict[str, Any] = {"ok": False, "error": {"code": str(code), "message": str(message)}}
    if request_id is not None:
        body["request_id"] = str(request_id)
    if trace_id is not None:
        body["trace_id"] = str(trace_id)
    if extra:
        body.update(extra)
    return body


def _get_style_preset(style_id: str):
    return STYLE_PRESETS.get(style_id)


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


def _record_action(name: str, params: dict):
    try:
        decision = getattr(controller, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is not None:
            executor.execute({"name": name, "params": params})
    except Exception:
        pass


def _rebuild_controller(mode: str, virtual_config: dict | None = None):
    global controller
    controller = create_application(action_notifier=None)
    _state["backend_mode"] = mode
    if virtual_config is not None:
        _state.setdefault("backend_config", {})
        _state["backend_config"]["virtual"] = dict(virtual_config)


def frontend_directory() -> Path | None:
    try:
        current = Path(__file__).resolve()
        for parent in current.parents:
            candidate = parent / "frontend"
            if candidate.exists() and candidate.is_dir():
                return candidate
    except Exception:
        return None
    return None
