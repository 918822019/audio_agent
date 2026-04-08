# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/observability/events.py
from typing import Any

from fastapi import WebSocket

from audio_agent.observability.event_hub import build_trace_event
from audio_agent.observability.event_hub import clear_trace_context
from audio_agent.observability.event_hub import get_trace_context
from audio_agent.observability.event_hub import next_trace_seq
from audio_agent.observability.event_hub import set_trace_context
from audio_agent.observability.event_hub import summarize_for_trace
from audio_agent.app.runtime import get_runtime_store


__all__ = [
    "build_trace_event",
    "clear_trace_context",
    "get_trace_context",
    "next_trace_seq",
    "set_trace_context",
    "summarize_for_trace",
    "register",
    "unregister",
    "broadcast",
    "notify",
]


    return get_runtime_store().event_hub
    """执行 `_hub` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """


    await _hub().register(ws)
    """执行 `register` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        ws (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """


    await _hub().unregister(ws)
    """执行 `unregister` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        ws (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """


    await _hub().broadcast(event)
    """执行 `broadcast` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        event (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """


def notify(event: Any) -> None:
    """执行 `notify` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        event (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    _hub().notify(event)
