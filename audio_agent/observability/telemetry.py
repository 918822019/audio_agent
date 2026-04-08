# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/observability/telemetry.py
from __future__ import annotations

"""Common telemetry support for traces, events, and logging."""

import logging
import time
from contextlib import contextmanager
from typing import Any, Iterator

from audio_agent.observability import events as obs_events
from audio_agent.logs import current_trace_ids
from audio_agent.logs import log_error
from audio_agent.logs import log_exception
from audio_agent.logs import log_info
from audio_agent.logs import log_warning


    def set_context(
    """执行 `TuneEventFacade` 相关逻辑。自动生成注释，请校验并补充。
    """
        self,
        request_id: str | None,
        trace_id: str | None,
    ) -> None:
        """设置context。自动生成注释，请校验并补充。
        
        Args:
            request_id (Any): 参数说明。
            trace_id (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        obs_events.set_trace_context(request_id, trace_id)

    def clear_context(self) -> None:
        """执行 `clear_context` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        obs_events.clear_trace_context()

    def summarize(self, value: Any) -> Any:
        """执行 `summarize` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            value (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return obs_events.summarize_for_trace(value)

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
        """执行 `emit_trace` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        obs_events.notify(
            obs_events.build_trace_event(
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
        """执行 `emit_named_event` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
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
        """执行 `notify_safe` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            event (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        try:
            obs_events.notify(event)
        except Exception:
            return


event_facade = TuneEventFacade()


    def __init__(self, request_id: str, trace_id: str, root_span: str):
    """执行 `TraceSession` 相关逻辑。自动生成注释，请校验并补充。
    """
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            request_id (Any): 参数说明。
            trace_id (Any): 参数说明。
            root_span (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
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
        """执行 `emit` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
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
    """执行 `trace_span` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        logger (Any): 参数说明。
        request_id (Any): 参数说明。
        trace_id (Any): 参数说明。
        span (Any): 参数说明。
        trace (Any): 参数说明。
        parent_span (Any): 参数说明。
        kind (Any): 参数说明。
        io_in (Any): 参数说明。
        **fields (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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
    """执行 `event_notify` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        event (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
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
    """执行 `__getattr__` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if name in _LEGACY_AUDIO_TUNE_EXPORTS:
        from audio_agent.backend.routes import audio_tune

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
