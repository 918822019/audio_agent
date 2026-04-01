from __future__ import annotations

import time
from contextlib import contextmanager, suppress
from typing import Any

from audio_agent.api import events as api_events


def emit_event_compat(
    event_type: str, request_id: str, trace_id: str, payload: dict[str, Any]
) -> None:
    with suppress(Exception):
        api_events.notify(
            {
                "event_type": event_type,
                "request_id": request_id,
                "trace_id": trace_id,
                "source": "api.tuning_llm",
                "payload": payload,
            }
        )


def trace_emit(
    *,
    request_id: str,
    trace_id: str,
    root_span: str,
    span: str,
    stage: str,
    status: str,
    kind: str = "internal",
    parent_span: str = "",
    elapsed_ms: float | None = None,
    fields: dict[str, Any] | None = None,
    io: dict[str, Any] | None = None,
) -> None:
    api_events.notify(
        api_events.build_trace_event(
            request_id=request_id,
            trace_id=trace_id,
            source="api.services.tuning_llm",
            span=span,
            parent_span=parent_span,
            stage=stage,
            status=status,
            kind=kind,
            elapsed_ms=elapsed_ms,
            fields=fields,
            io=io,
            trace={
                "root_span": root_span,
                "depth": 0 if not parent_span else 1,
                "component": "api.services.tuning_llm",
            },
        )
    )


@contextmanager
def trace_span(
    *,
    request_id: str,
    trace_id: str,
    root_span: str,
    span: str,
    kind: str = "internal",
    parent_span: str = "",
    fields: dict[str, Any] | None = None,
    io_in: dict[str, Any] | None = None,
):
    started = time.perf_counter()
    trace_emit(
        request_id=request_id,
        trace_id=trace_id,
        root_span=root_span,
        span=span,
        stage="start",
        status="ok",
        kind=kind,
        parent_span=parent_span,
        fields=fields or {},
        io={"in": api_events.summarize_for_trace(io_in or {})},
    )
    try:
        yield
        trace_emit(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=span,
            stage="end",
            status="ok",
            kind=kind,
            parent_span=parent_span,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
        )
    except Exception as e:
        trace_emit(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=span,
            stage="end",
            status="error",
            kind=kind,
            parent_span=parent_span,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            fields={"error": str(e)},
        )
        raise
