from __future__ import annotations

"""通用 telemetry 支撑。

集中承载 trace context、事件 facade 与日志辅助，避免将这些基础设施
长期塞在 audio tune 业务目录下。
"""

import logging
import time
from contextlib import contextmanager
from typing import Any, Iterator

from audio_agent.api import events as api_events
from audio_agent.logs import current_trace_ids
from audio_agent.logs import log_error
from audio_agent.logs import log_exception
from audio_agent.logs import log_info
from audio_agent.logs import log_warning


class TuneEventFacade:
    def set_context(
        self,
        request_id: str | None,
        trace_id: str | None,
    ) -> None:
        api_events.set_trace_context(request_id, trace_id)

    def clear_context(self) -> None:
        api_events.clear_trace_context()

    def summarize(self, value: Any) -> Any:
        return api_events.summarize_for_trace(value)

    def emit_trace(
        self,
        *,
        request_id: str,
        trace_id: str,
        root_span: str,
        span: str,
        parent_span: str = "",
        stage: str,
        status: str,
        kind: str = "internal",
        elapsed_ms: float | None = None,
        fields: dict[str, Any] | None = None,
        io: dict[str, Any] | None = None,
        source: str = "api.audio_tune",
    ) -> None:
        api_events.notify(
            api_events.build_trace_event(
                request_id=request_id,
                trace_id=trace_id,
                source=source,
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
                    "component": source,
                },
            )
        )

    def emit_named_event(
        self,
        *,
        event_type: str,
        request_id: str,
        trace_id: str,
        payload: dict[str, Any],
        source: str = "api.audio_tune",
    ) -> None:
        self.notify_safe(
            {
                "event_type": event_type,
                "request_id": request_id,
                "trace_id": trace_id,
                "source": source,
                "payload": payload,
            }
        )

    def notify_safe(self, event: dict[str, Any]) -> None:
        try:
            api_events.notify(event)
        except Exception:
            return


event_facade = TuneEventFacade()


class TraceSession:
    def __init__(self, request_id: str, trace_id: str, root_span: str):
        self.request_id = request_id
        self.trace_id = trace_id
        self.root_span = root_span

    def emit(
        self,
        *,
        span: str,
        stage: str,
        status: str,
        kind: str = "internal",
        parent_span: str | None = None,
        elapsed_ms: float | None = None,
        fields: dict[str, Any] | None = None,
        io: dict[str, Any] | None = None,
    ) -> None:
        event_facade.emit_trace(
            request_id=self.request_id,
            trace_id=self.trace_id,
            root_span=self.root_span,
            span=span,
            parent_span=parent_span or "",
            stage=stage,
            status=status,
            kind=kind,
            elapsed_ms=elapsed_ms,
            fields=fields,
            io=io,
        )


@contextmanager
def trace_span(
    logger: logging.Logger,
    request_id: str,
    trace_id: str,
    span: str,
    trace: TraceSession | None = None,
    parent_span: str | None = None,
    kind: str = "internal",
    io_in: dict[str, Any] | None = None,
    **fields: Any,
) -> Iterator[None]:
    started = time.perf_counter()
    safe_fields = {k: v for k, v in fields.items() if v is not None}

    log_info(
        logger,
        "trace_start span=%s fields=%s io_in=%s",
        span,
        safe_fields,
        event_facade.summarize(io_in or {}),
        request_id=request_id,
        trace_id=trace_id,
    )

    if trace is not None:
        trace.emit(
            span=span,
            stage="start",
            status="ok",
            kind=kind,
            parent_span=parent_span,
            fields=safe_fields,
            io={"in": event_facade.summarize(io_in or {})},
        )

    try:
        yield
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        log_info(
            logger,
            "trace_end span=%s elapsed_ms=%s",
            span,
            elapsed_ms,
            request_id=request_id,
            trace_id=trace_id,
        )
        if trace is not None:
            trace.emit(
                span=span,
                stage="end",
                status="ok",
                kind=kind,
                parent_span=parent_span,
                elapsed_ms=elapsed_ms,
            )
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        log_exception(
            logger,
            "trace_error span=%s elapsed_ms=%s error=%s",
            span,
            elapsed_ms,
            str(exc),
            request_id=request_id,
            trace_id=trace_id,
        )
        if trace is not None:
            trace.emit(
                span=span,
                stage="end",
                status="error",
                kind=kind,
                parent_span=parent_span,
                elapsed_ms=elapsed_ms,
                fields={"error": str(exc)},
            )
        raise


def event_notify(event: dict[str, Any]) -> None:
    event_facade.notify_safe(event)


_LEGACY_AUDIO_TUNE_EXPORTS = {
    "TuneQueryContext",
    "ABJudgeQueryContext",
    "parse_bool",
    "resolve_trace_ids",
    "text_preview",
    "secret_present",
    "normalize_mode",
    "build_tune_query_context",
    "build_ab_query_context",
    "build_ab_service_io",
    "emit_ab_success_summary",
    "handle_ab_exception",
    "emit_tune_chain_summary",
    "build_tune_success_summary_payload",
    "build_tune_error_summary_payload",
    "emit_tune_final_summary_trace",
    "TuneServiceResult",
}


def __getattr__(name: str) -> Any:
    if name in _LEGACY_AUDIO_TUNE_EXPORTS:
        from audio_agent.api.routes import audio_tune

        return getattr(audio_tune, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


__all__ = [
    "TuneEventFacade",
    "event_facade",
    "current_trace_ids",
    "log_info",
    "log_warning",
    "log_error",
    "log_exception",
    "TraceSession",
    "trace_span",
    "event_notify",
    *_LEGACY_AUDIO_TUNE_EXPORTS,
]
