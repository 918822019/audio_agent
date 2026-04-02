from __future__ import annotations

from dataclasses import dataclass
import logging
import time
import traceback
import urllib.request
import uuid
from typing import Any, cast

from fastapi import APIRouter, File, Form, UploadFile

from audio_agent.logs import get_logger
from audio_agent.api.services.error_utils import (
    build_error,
    normalize_error_code,
)
from audio_agent.api.services import tuning_llm
from audio_agent.observability.telemetry import event_facade
from audio_agent.observability.telemetry import (
    TraceSession,
    event_notify,
    log_exception,
    log_info,
    trace_span,
)
from audio_agent.llm.tuning import adapter as llm_adapter
from audio_agent.api.services.tuning.contracts.result_models import (
    ABJudgeServiceResult,
    ABJudgeTraceSummary,
    TuneChainSummary,
    TuneServiceResult,
    TuneTraceSummary,
)
from audio_agent.api.services.tuning.responses.builder import (
    postprocess_tune_service_output,
)

router = APIRouter()

logger = get_logger("audio_agent.backend.routes.audio_tune")

# 兼容别名：现有测试与 monkeypatch 仍通过 tune_service 访问运行时实现。
tune_service = tuning_llm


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


def _run_tune_service(
    *,
    q: TuneQueryContext,
    file: UploadFile,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
) -> TuneServiceResult:
    raw_out = tuning_llm.run_audio_tune(
        upload_file=file,
        mode=q.requested_mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=q.req_id,
        trace_id=q.trc_id,
        logger=logger,
    )
    raw = cast(
        dict[str, Any],
        postprocess_tune_service_output(
            out=raw_out,
            request_id=q.req_id,
            trace_id=q.trc_id,
            requested_mode=q.requested_mode,
            resolved_mode=q.resolved_mode,
            max_steps=max_steps,
        ),
    )
    return TuneServiceResult.from_dict(raw)


def _handle_tune_success(
    *, q: TuneQueryContext, trace: TraceSession, out: TuneServiceResult
) -> dict[str, Any]:
    log_info(
        logger,
        (
            "trace_summary endpoint=audio_tune_endpoint "
            "ok=%s steps=%s actions=%s output=%s"
        ),
        out.ok,
        out.history_count,
        out.actions_count,
        event_facade.summarize(
            {
                "mode": out.mode,
                "request": out.request,
                "evaluation": out.evaluation,
                "auto_judge": out.auto_judge,
                "history_head": out.history[:2],
                "actions_head": out.actions[:2],
            }
        ),
        request_id=q.req_id,
        trace_id=q.trc_id,
    )

    emit_tune_final_summary_trace(trace=trace, out=out)
    emit_tune_chain_summary(
        req_id=q.req_id,
        trc_id=q.trc_id,
        payload=build_tune_success_summary_payload(q=q, out=out),
    )
    return out.to_dict()


def _handle_tune_service_error(
    *, q: TuneQueryContext, trace: TraceSession, out: TuneServiceResult
) -> dict[str, Any]:
    log_info(
        logger,
        "trace_summary endpoint=audio_tune_endpoint service_failed error=%s",
        event_facade.summarize(out.error),
        request_id=q.req_id,
        trace_id=q.trc_id,
    )

    trace.emit(
        span="audio_tune_endpoint",
        parent_span="",
        stage="summary",
        status="error",
        kind="summary",
        io={"out": event_facade.summarize(out.to_dict())},
    )

    emit_tune_chain_summary(
        req_id=q.req_id,
        trc_id=q.trc_id,
        payload=build_tune_error_summary_payload(q=q, out=out),
    )
    return out.to_dict()


def _handle_tune_exception(
    *, q: TuneQueryContext, trace: TraceSession, err: Exception
) -> dict[str, Any]:
    tb = traceback.format_exc()
    log_info(
        logger,
        "audio_tune_failed_with_traceback\n%s",
        tb,
        request_id=q.req_id,
        trace_id=q.trc_id,
    )

    trace.emit(
        span="audio_tune_endpoint",
        parent_span="",
        stage="summary",
        status="error",
        kind="summary",
        fields={"error": str(err)},
        io={"out": {"ok": False, "error": str(err)}},
    )

    emit_tune_chain_summary(
        req_id=q.req_id,
        trc_id=q.trc_id,
        payload=build_tune_error_summary_payload(q=q, error=str(err)),
    )

    return build_error(
        code="audio_tune_failed",
        message=str(err),
        request_id=q.req_id,
        trace_id=q.trc_id,
    )


def handle_audio_tune_endpoint(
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
):
    q = build_tune_query_context(
        file=file,
        mode=mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )

    event_facade.set_context(q.req_id, q.trc_id)
    trace = TraceSession(q.req_id, q.trc_id, "audio_tune_endpoint")

    with trace_span(
        logger,
        q.req_id,
        q.trc_id,
        "audio_tune_endpoint",
        trace=trace,
        parent_span="",
        kind="server",
        io_in=q.io_in,
        filename=getattr(file, "filename", "<unknown>"),
        mode=mode,
    ):
        try:
            with trace_span(
                logger,
                q.req_id,
                q.trc_id,
                "service.run_audio_tune",
                trace=trace,
                parent_span="audio_tune_endpoint",
                kind="service_call",
                io_in={
                    "requested_mode": q.requested_mode,
                    "resolved_mode": q.resolved_mode,
                    "llm_enabled": q.llm_enabled,
                    "prompt_empty": q.prompt_empty,
                    "prompt_preview": q.prompt_text[:200],
                },
                resolved_mode=q.resolved_mode,
                llm_enabled=q.llm_enabled,
            ):
                out = _run_tune_service(
                    q=q,
                    file=file,
                    max_steps=max_steps,
                    min_step_ms=min_step_ms,
                    prompt=prompt,
                    use_llm=use_llm,
                    llm_api_key=llm_api_key,
                )

            if not out.ok:
                return _handle_tune_service_error(q=q, trace=trace, out=out)

            return _handle_tune_success(q=q, trace=trace, out=out)
        except Exception as err:
            return _handle_tune_exception(q=q, trace=trace, err=err)
        finally:
            event_facade.clear_context()


@router.post("/audio/tune", summary="上传音频并调优，返回调优后音频")
@router.post("/tune", summary="上传音频并调优（legacy 路径）")
def audio_tune_endpoint(
    file: UploadFile = File(...),
    mode: str = Form("agent"),
    max_steps: int = Form(5),
    min_step_ms: int = Form(120),
    prompt: str = Form(""),
    use_llm: str = Form("true"),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    return handle_audio_tune_endpoint(
        file=file,
        mode=mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )


@router.post("/audio/ab_judge", summary="上传两段音频做 AB 评测")
@router.post("/ab_judge", summary="上传两段音频做 AB 评测（legacy 路径）")
async def audio_ab_judge_endpoint(
    before_file: UploadFile = File(...),
    after_file: UploadFile = File(...),
    prompt: str = Form(""),
    mime_type: str = Form("audio/wav"),
    before_mime_type: str = Form(""),
    after_mime_type: str = Form(""),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    return await handle_audio_ab_judge_endpoint(
        before_file=before_file,
        after_file=after_file,
        prompt=prompt,
        mime_type=mime_type,
        before_mime_type=before_mime_type,
        after_mime_type=after_mime_type,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )


async def handle_audio_ab_judge_endpoint(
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
):
    resolved_mime = str(mime_type or "").strip()
    resolved_before_mime = (
        str(before_mime_type or "").strip()
        or str(getattr(before_file, "content_type", "") or "").strip()
        or resolved_mime
        or "audio/wav"
    )
    resolved_after_mime = (
        str(after_mime_type or "").strip()
        or str(getattr(after_file, "content_type", "") or "").strip()
        or resolved_mime
        or "audio/wav"
    )
    resolved_mime = resolved_mime or resolved_before_mime or resolved_after_mime

    q = build_ab_query_context(
        before_file=before_file,
        after_file=after_file,
        prompt=prompt,
        mime_type=resolved_mime,
        before_mime_type=resolved_before_mime,
        after_mime_type=resolved_after_mime,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )

    event_facade.set_context(q.req_id, q.trc_id)
    trace = TraceSession(q.req_id, q.trc_id, "audio_ab_judge_endpoint")

    with trace_span(
        logger,
        q.req_id,
        q.trc_id,
        "audio_ab_judge_endpoint",
        trace=trace,
        parent_span="",
        kind="server",
        io_in=q.io_in,
        before_filename=getattr(before_file, "filename", "<unknown>"),
        after_filename=getattr(after_file, "filename", "<unknown>"),
    ):
        before_bytes = await before_file.read()
        after_bytes = await after_file.read()

        try:
            with trace_span(
                logger,
                q.req_id,
                q.trc_id,
                "service.make_ab_judge_result",
                trace=trace,
                parent_span="audio_ab_judge_endpoint",
                kind="service_call",
                io_in=build_ab_service_io(
                    before_bytes=before_bytes,
                    after_bytes=after_bytes,
                    prompt=prompt,
                    mime_type=resolved_mime,
                    before_mime_type=resolved_before_mime,
                    after_mime_type=resolved_after_mime,
                    llm_api_key=llm_api_key,
                ),
            ):
                out = ABJudgeServiceResult.from_dict(
                    cast(
                        dict[str, Any],
                        tune_service.make_ab_judge_result(
                            prompt=prompt,
                            before_bytes=before_bytes,
                            after_bytes=after_bytes,
                            mime_type=resolved_mime,
                            before_mime_type=resolved_before_mime,
                            after_mime_type=resolved_after_mime,
                            llm_api_key=llm_api_key,
                            request_id=q.req_id,
                            trace_id=q.trc_id,
                            notify_fn=event_notify,
                            err_builder=build_error,
                        ),
                    )
                )

            emit_ab_success_summary(trace=trace, out=out)
            return out.to_dict()
        except Exception as err:
            return handle_ab_exception(
                logger=logger,
                q=q,
                trace=trace,
                err=err,
            )
        finally:
            event_facade.clear_context()


__all__ = [
    "router",
    "audio_tune_endpoint",
    "audio_ab_judge_endpoint",
    "logger",
    "tune_service",
    "_run_tune_service",
    "_handle_tune_success",
    "_handle_tune_service_error",
    "_handle_tune_exception",
    "handle_audio_tune_endpoint",
    "handle_audio_ab_judge_endpoint",
    "urllib",
    "llm_adapter",
]
