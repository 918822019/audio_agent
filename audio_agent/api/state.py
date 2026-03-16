from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from audio_agent.app import create_application
from audio_agent.api.style_presets import (
    STYLE_PRESETS as _STYLE_PRESETS,
    get_style_preset,
    target_center_db,
)
from audio_agent.api.tune.contracts import (
    STYLE_PROMPT_HINTS as _STYLE_PROMPT_HINTS,
)


STYLE_PRESETS = _STYLE_PRESETS
STYLE_PROMPT_HINTS = _STYLE_PROMPT_HINTS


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


def _default_runtime_state() -> dict[str, Any]:
    return {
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
        "live_control": {"running": False, "style_id": "natural_chat", "interval": 2.0},
    }


@dataclass
class AppStateStore:
    controller: Any = field(default_factory=lambda: create_application(action_notifier=None))
    state: dict[str, Any] = field(default_factory=_default_runtime_state)

    def rebuild_controller(self, mode: str, virtual_config: dict | None = None) -> None:
        self.controller = create_application(action_notifier=None)
        self.state["backend_mode"] = mode
        if virtual_config is not None:
            self.state.setdefault("backend_config", {})
            self.state["backend_config"]["virtual"] = dict(virtual_config)


_store = AppStateStore()

# 兼容旧调用方
controller = _store.controller
_state = _store.state


def _sync_compat_refs() -> None:
    global controller, _state
    controller = _store.controller
    _state = _store.state


def get_store() -> AppStateStore:
    return _store


def _err(
    code: str,
    message: str,
    *,
    request_id: str | None = None,
    trace_id: str | None = None,
    **extra: Any
) -> dict:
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


def _get_style_preset(style_id: str):
    return get_style_preset(style_id)


def _target_center_db(style_id: str) -> float | None:
    return target_center_db(style_id)


def _record_action(name: str, params: dict):
    try:
        decision = getattr(_store.controller, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is not None:
            executor.execute({"name": name, "params": params})
    except Exception:
        pass


def _rebuild_controller(mode: str, virtual_config: dict | None = None):
    _store.rebuild_controller(mode, virtual_config)
    _sync_compat_refs()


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
