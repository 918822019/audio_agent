from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .bootstrap import create_application
from audio_agent.observability.event_hub import EventHub


CreateApplicationFn = Callable[..., Any]


def _default_mic_profile() -> dict[str, float]:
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
        "live_control": {
            "running": False,
            "style_id": "natural_chat",
            "interval": 2.0,
        },
    }


@dataclass(slots=True)
class RuntimeStore:
    controller_factory: CreateApplicationFn = create_application
    event_hub: EventHub = field(default_factory=EventHub)
    state: dict[str, Any] = field(default_factory=_default_runtime_state)
    _controller: Any | None = field(default=None, init=False, repr=False)

    @property
    def controller(self) -> Any:
        if self._controller is None:
            self._controller = self._build_controller()
        return self._controller

    def rebuild_controller(
        self,
        mode: str,
        virtual_config: dict[str, Any] | None = None,
    ) -> None:
        self._controller = self._build_controller()
        self.state["backend_mode"] = mode
        if virtual_config is not None:
            self.state.setdefault("backend_config", {})
            self.state["backend_config"]["virtual"] = dict(virtual_config)

    def _build_controller(self) -> Any:
        return self.controller_factory(action_notifier=None)


class ControllerProxy:
    __slots__ = ("_store",)

    def __init__(self, store: RuntimeStore):
        self._store = store

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store.controller, name)

    def __repr__(self) -> str:
        return repr(self._store.controller)


_runtime_store = RuntimeStore()
_controller_proxy = ControllerProxy(_runtime_store)


def get_runtime_store() -> RuntimeStore:
    return _runtime_store


def get_controller_proxy() -> ControllerProxy:
    return _controller_proxy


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
