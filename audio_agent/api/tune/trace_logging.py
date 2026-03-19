from __future__ import annotations

import logging
from typing import Any

from audio_agent.api import events as api_events


def current_trace_ids() -> tuple[str, str]:
    try:
        req_id, trc_id = api_events.get_trace_context()
        return str(req_id or "-"), str(trc_id or "-")
    except Exception:
        return "-", "-"


def log_info(logger: logging.Logger, msg: str, *args: Any) -> None:
    req_id, trc_id = current_trace_ids()
    logger.info(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def log_warning(logger: logging.Logger, msg: str, *args: Any) -> None:
    req_id, trc_id = current_trace_ids()
    logger.warning(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def log_error(logger: logging.Logger, msg: str, *args: Any) -> None:
    req_id, trc_id = current_trace_ids()
    logger.error(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})
