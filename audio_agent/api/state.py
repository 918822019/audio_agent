# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/state.py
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
    """执行 `_sync_compat_refs` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    global _state
    _state = _store.state


    return _store
    """获取store。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """


def _err(
    code: str,
    message: str,
    *,
    request_id: str | None = None,
    trace_id: str | None = None,
    **extra: Any,
) -> dict:
    """执行 `_err` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        code (Any): 参数说明。
        message (Any): 参数说明。
        **extra (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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


    return get_style_preset(style_id)
    """执行 `_get_style_preset` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        style_id (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


    return target_center_db(style_id)
    """执行 `_target_center_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        style_id (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


def _record_action(name: str, params: dict):
    """执行 `_record_action` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
        params (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    try:
        decision = getattr(_store.controller, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is not None:
            executor.execute({"name": name, "params": params})
    except Exception:
        pass


def _rebuild_controller(mode: str, virtual_config: dict | None = None):
    """执行 `_rebuild_controller` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        mode (Any): 参数说明。
        virtual_config (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    _store.rebuild_controller(mode, virtual_config)
    _sync_compat_refs()
