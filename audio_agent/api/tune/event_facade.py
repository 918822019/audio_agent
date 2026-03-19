from __future__ import annotations

from typing import Any

from audio_agent.api import events as api_events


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
