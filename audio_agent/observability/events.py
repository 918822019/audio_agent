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


def _hub():
    return get_runtime_store().event_hub


async def register(ws: WebSocket) -> None:
    await _hub().register(ws)


async def unregister(ws: WebSocket) -> None:
    await _hub().unregister(ws)


async def broadcast(event: Any) -> None:
    await _hub().broadcast(event)


def notify(event: Any) -> None:
    _hub().notify(event)
