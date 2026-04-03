"""AB judge HTTP 层辅助逻辑：query context 构建、IO 快照、成功摘要发射、异常处理。

原逻辑散落在 audio_agent.backend.routes.audio_tune，
现迁入 judgement 子包集中管理所有 judge 相关逻辑。
audio_tune.py 保留同名符号作为 import 转发，保持接口不变。
"""

from __future__ import annotations

import logging
import time
import uuid
from dataclasses import dataclass
from typing import Any

from fastapi import UploadFile

from audio_agent.api.services.error_utils import build_error
from audio_agent.api.services.tuning.contracts.result_models import (
    ABJudgeServiceResult,
    ABJudgeTraceSummary,
)
from audio_agent.observability.telemetry import (
    TraceSession,
    event_facade,
    log_exception,
)


# ---------------------------------------------------------------------------
# 数据类
# ---------------------------------------------------------------------------


@dataclass
class ABJudgeQueryContext:
    req_id: str
    trc_id: str
    prompt_text: str
    endpoint_started: float
    io_in: dict[str, Any]


# ---------------------------------------------------------------------------
# 工具函数
# ---------------------------------------------------------------------------


def _resolve_trace_ids(
    request_id: str | None,
    trace_id: str | None,
) -> tuple[str, str]:
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)
    return req_id, trc_id


def _text_preview(value: Any, limit: int = 200) -> str:
    return str(value or "")[:limit]


def _secret_present(value: Any) -> bool:
    return bool(str(value or "").strip())


# ---------------------------------------------------------------------------
# Query context 构建
# ---------------------------------------------------------------------------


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
    req_id, trc_id = _resolve_trace_ids(request_id, trace_id)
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
            "prompt_preview": _text_preview(prompt_text),
            "mime_type": mime_type,
            "before_mime_type": before_mime_type,
            "after_mime_type": after_mime_type,
            "llm_api_key_present": _secret_present(llm_api_key),
        },
    )


# ---------------------------------------------------------------------------
# 服务层 IO 快照
# ---------------------------------------------------------------------------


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
        "prompt_preview": _text_preview(prompt_text),
        "llm_api_key_present": _secret_present(llm_api_key),
    }


# ---------------------------------------------------------------------------
# 成功摘要发射
# ---------------------------------------------------------------------------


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
        reason_preview=_text_preview(out.reason, 240),
    )
    trace.emit(
        span="audio_ab_judge_endpoint",
        parent_span="",
        stage="summary",
        status="ok",
        kind="summary",
        io={"out": summary.to_io_out()},
    )


# ---------------------------------------------------------------------------
# 异常处理
# ---------------------------------------------------------------------------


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
