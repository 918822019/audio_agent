from __future__ import annotations

import logging
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Iterator, cast

from fastapi import UploadFile

from audio_agent.api.services.error_utils import (
    build_error,
    normalize_error_code,
)
from audio_agent.api.tune.event_facade import event_facade
from audio_agent.api.tune.models import (
    ABJudgeServiceResult,
    ABJudgeTraceSummary,
    TuneChainSummary,
    TuneServiceResult,
    TuneTraceSummary,
)


@dataclass
class TuneQueryContext:
    req_id: str
    trc_id: str
    requested_mode: str
    resolved_mode: str
    llm_enabled: bool
    prompt_text: str
    prompt_empty: bool
    endpoint_started: float
    io_in: dict[str, Any]


@dataclass
class ABJudgeQueryContext:
    req_id: str
    trc_id: str
    prompt_text: str
    endpoint_started: float
    io_in: dict[str, Any]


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


def log_info(
    logger: logging.Logger,
    msg: str,
    *args: Any,
    request_id: str | None = None,
    trace_id: str | None = None,
) -> None:
    logger.info(
        msg,
        *args,
        extra={"request_id": request_id or "-", "trace_id": trace_id or "-"},
    )


def log_exception(
    logger: logging.Logger,
    msg: str,
    *args: Any,
    request_id: str | None = None,
    trace_id: str | None = None,
) -> None:
    logger.exception(
        msg,
        *args,
        extra={"request_id": request_id or "-", "trace_id": trace_id or "-"},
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


def parse_bool(v: Any, default: bool = False) -> bool:
    if isinstance(v, bool):
        return v
    if v is None:
        return default
    s = str(v).strip().lower()
    if s in {"1", "true", "yes", "y", "on"}:
        return True
    if s in {"0", "false", "no", "n", "off"}:
        return False
    return default


def resolve_trace_ids(
    request_id: str | None,
    trace_id: str | None,
) -> tuple[str, str]:
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)
    return req_id, trc_id


def text_preview(value: Any, limit: int = 200) -> str:
    return str(value or "")[:limit]


def secret_present(value: Any) -> bool:
    return bool(str(value or "").strip())


def normalize_mode(_incoming_mode: str | None) -> str:
    return "agent"


def build_tune_query_context(
    *,
    file: UploadFile,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
) -> TuneQueryContext:
    req_id, trc_id = resolve_trace_ids(request_id, trace_id)
    requested_mode = str(mode or "agent")
    resolved_mode = normalize_mode(mode)
    llm_enabled = parse_bool(use_llm, True)
    prompt_text = str(prompt or "")

    return TuneQueryContext(
        req_id=req_id,
        trc_id=trc_id,
        requested_mode=requested_mode,
        resolved_mode=resolved_mode,
        llm_enabled=llm_enabled,
        prompt_text=prompt_text,
        prompt_empty=len(prompt_text.strip()) == 0,
        endpoint_started=time.perf_counter(),
        io_in={
            "endpoint": "/audio/tune",
            "filename": getattr(file, "filename", "<unknown>"),
            "mode": mode,
            "max_steps": max_steps,
            "min_step_ms": min_step_ms,
            "prompt_len": len(prompt_text),
            "prompt_text_preview": text_preview(prompt_text),
            "use_llm": use_llm,
            "llm_api_key_present": secret_present(llm_api_key),
        },
    )


def build_ab_query_context(
    *,
    before_file: UploadFile,
    after_file: UploadFile,
    prompt: str,
    mime_type: str,
    before_mime_type: str = "",
    after_mime_type: str = "",
    llm_api_key: str,
    request_id: str,
    trace_id: str,
) -> ABJudgeQueryContext:
    req_id, trc_id = resolve_trace_ids(request_id, trace_id)
    prompt_text = str(prompt or "")
    return ABJudgeQueryContext(
        req_id=req_id,
        trc_id=trc_id,
        prompt_text=prompt_text,
        endpoint_started=time.perf_counter(),
        io_in={
            "endpoint": "/audio/ab_judge",
            "before_filename": getattr(before_file, "filename", "<unknown>"),
            "after_filename": getattr(after_file, "filename", "<unknown>"),
            "prompt_len": len(prompt_text),
            "prompt_preview": text_preview(prompt_text),
            "mime_type": mime_type,
            "before_mime_type": before_mime_type,
            "after_mime_type": after_mime_type,
            "llm_api_key_present": secret_present(llm_api_key),
        },
    )


def build_ab_service_io(
    *,
    before_bytes: bytes,
    after_bytes: bytes,
    prompt: str,
    mime_type: str,
    before_mime_type: str = "",
    after_mime_type: str = "",
    llm_api_key: str,
) -> dict[str, Any]:
    prompt_text = str(prompt or "")
    return {
        "before_bytes_len": len(before_bytes),
        "after_bytes_len": len(after_bytes),
        "mime_type": mime_type,
        "before_mime_type": before_mime_type,
        "after_mime_type": after_mime_type,
        "prompt_len": len(prompt_text),
        "prompt_preview": text_preview(prompt_text),
        "llm_api_key_present": secret_present(llm_api_key),
    }


def emit_ab_success_summary(
    *,
    trace: TraceSession,
    out: ABJudgeServiceResult,
) -> None:
    summary = ABJudgeTraceSummary(
        ok=out.ok,
        winner=out.winner,
        confidence=out.confidence,
        elapsed_ms=out.elapsed_ms,
        scores=event_facade.summarize(out.scores),
        reason_preview=text_preview(out.reason, 240),
    )
    trace.emit(
        span="audio_ab_judge_endpoint",
        parent_span="",
        stage="summary",
        status="ok",
        kind="summary",
        io={"out": summary.to_io_out()},
    )


def handle_ab_exception(
    *,
    logger: logging.Logger,
    q: ABJudgeQueryContext,
    trace: TraceSession,
    err: Exception,
) -> dict[str, Any]:
    log_exception(
        logger,
        "audio_ab_judge_endpoint_failed",
        request_id=q.req_id,
        trace_id=q.trc_id,
    )

    trace.emit(
        span="audio_ab_judge_endpoint",
        parent_span="",
        stage="summary",
        status="error",
        kind="summary",
        fields={"error": str(err)},
        io={"out": {"ok": False, "error": str(err)}},
    )

    return build_error(
        code="ab_judge_failed",
        message=str(err),
        request_id=q.req_id,
        trace_id=q.trc_id,
    )


def emit_tune_chain_summary(
    *, req_id: str, trc_id: str, payload: TuneChainSummary
) -> None:
    event_facade.emit_named_event(
        event_type="tune_chain_summary",
        request_id=req_id,
        trace_id=trc_id,
        payload=payload.to_payload(),
    )


def build_tune_success_summary_payload(
    *, q: TuneQueryContext, out: TuneServiceResult
) -> TuneChainSummary:
    raw_agent_debug = out.raw.get("agent_debug")
    agent_debug: dict[str, Any] = (
        cast(dict[str, Any], raw_agent_debug)
        if isinstance(raw_agent_debug, dict)
        else {}
    )
    return TuneChainSummary(
        ok=True,
        endpoint="/audio/tune",
        requested_mode=q.requested_mode,
        resolved_mode=q.resolved_mode,
        service_ok=True,
        steps=out.history_count,
        actions=out.actions_count,
        fit=(
            str(out.evaluation.get("fit"))
            if out.evaluation.get("fit") is not None
            else None
        ),
        stop_reason=out.stop_reason,
        best_step=out.best_step,
        best_score=out.best_score,
        llm_invalid_count=agent_debug.get("llm_invalid_count"),
        forced_numeric_count=agent_debug.get("forced_numeric_count"),
        total_elapsed_ms=round(
            (time.perf_counter() - q.endpoint_started) * 1000.0,
            2,
        ),
    )


def build_tune_error_summary_payload(
    *,
    q: TuneQueryContext,
    out: TuneServiceResult | None = None,
    error: str | None = None,
) -> TuneChainSummary:
    total_elapsed_ms = round(
        (time.perf_counter() - q.endpoint_started) * 1000.0,
        2,
    )
    steps: int | None = None
    actions: int | None = None
    stop_reason: str | None = None
    error_val: Any = None
    error_code: str | None = None

    if isinstance(out, TuneServiceResult):
        code = out.error.get("code") if out.error else None
        steps = out.history_count
        actions = out.actions_count
        stop_reason = out.stop_reason
        error_val = event_facade.summarize(out.error)
        error_code = normalize_error_code(code)

    if error is not None:
        error_val = error
        error_code = normalize_error_code("audio_tune_failed")

    return TuneChainSummary(
        ok=False,
        endpoint="/audio/tune",
        requested_mode=q.requested_mode,
        resolved_mode=q.resolved_mode,
        service_ok=False,
        total_elapsed_ms=total_elapsed_ms,
        steps=steps,
        actions=actions,
        stop_reason=stop_reason,
        error=error_val,
        error_code=error_code,
    )


def emit_tune_final_summary_trace(
    *, trace: TraceSession, out: TuneServiceResult
) -> None:
    summary = TuneTraceSummary(
        ok=out.ok,
        mode=out.mode,
        history_len=out.history_count,
        actions_len=out.actions_count,
        history_head=event_facade.summarize(out.history[:3]),
        actions_head=event_facade.summarize(out.actions[:3]),
        features=event_facade.summarize(out.features),
        evaluation=event_facade.summarize(out.evaluation),
        tuning_profile=event_facade.summarize(out.tuning_profile),
        auto_judge=event_facade.summarize(out.auto_judge),
        has_audio_base64=isinstance(out.raw.get("audio_base64"), str),
        audio_base64_len=len(out.raw.get("audio_base64") or ""),
    )
    trace.emit(
        span="audio_tune_endpoint",
        parent_span="",
        stage="summary",
        status="ok",
        kind="summary",
        fields=summary.to_fields(),
        io={"out": summary.to_io_out()},
    )
