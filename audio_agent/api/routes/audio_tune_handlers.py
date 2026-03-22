from __future__ import annotations

import logging
import traceback
from typing import Any, cast

from fastapi import UploadFile

from audio_agent.api.services.error_utils import build_error
from audio_agent.api.services.tuning_port import get_tuning_service
from audio_agent.api.tune.event_facade import event_facade
from audio_agent.api.tune.handler_support import (
    TraceSession,
    TuneQueryContext,
    build_ab_query_context,
    build_ab_service_io,
    build_tune_error_summary_payload,
    build_tune_query_context,
    build_tune_success_summary_payload,
    emit_ab_success_summary,
    emit_tune_chain_summary,
    emit_tune_final_summary_trace,
    event_notify,
    handle_ab_exception,
    log_info,
    trace_span,
)
from audio_agent.api.tune.models import ABJudgeServiceResult, TuneServiceResult

logger = logging.getLogger("audio_agent.api.audio_tune")
tune_service = get_tuning_service()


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
    raw = cast(
        dict[str, Any],
        tune_service.run_audio_tune(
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
