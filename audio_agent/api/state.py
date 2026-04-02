from __future__ import annotations

from typing import Any

from audio_agent.app.runtime import ControllerProxy
from audio_agent.app.runtime import RuntimeStore
from audio_agent.app.runtime import frontend_directory
from audio_agent.app.runtime import get_controller_proxy
from audio_agent.app.runtime import get_runtime_store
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

__all__ = [
    "AppStateStore",
    "STYLE_PRESETS",
    "STYLE_PROMPT_HINTS",
    "controller",
    "_state",
    "get_store",
    "_err",
    "_record_action",
    "_rebuild_controller",
    "frontend_directory",
]

AppStateStore = RuntimeStore


_store = get_runtime_store()

# 兼容旧调用方
controller: ControllerProxy = get_controller_proxy()
_state = _store.state


def _sync_compat_refs() -> None:
    global _state
    _state = _store.state


def get_store() -> AppStateStore:
    return _store


def _err(
    code: str,
    message: str,
    *,
    request_id: str | None = None,
    trace_id: str | None = None,
    **extra: Any,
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
