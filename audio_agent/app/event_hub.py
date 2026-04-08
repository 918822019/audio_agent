"""App 层对 observability.event_hub 的薄封装与导出。

本模块将底层的 `EventHub` 与相关工具函数导出为应用层可直接使用的符号，
便于上层不必直接依赖 observability 包的内部路径。
"""

from audio_agent.observability import event_hub as _event_hub


EventHub = _event_hub.EventHub
build_trace_event = _event_hub.build_trace_event
clear_trace_context = _event_hub.clear_trace_context
get_trace_context = _event_hub.get_trace_context
next_trace_seq = _event_hub.next_trace_seq
set_trace_context = _event_hub.set_trace_context
summarize_for_trace = _event_hub.summarize_for_trace


__all__ = [
    "EventHub",
    "build_trace_event",
    "clear_trace_context",
    "get_trace_context",
    "next_trace_seq",
    "set_trace_context",
    "summarize_for_trace",
]
