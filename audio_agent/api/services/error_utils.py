from __future__ import annotations

from typing import Any


JsonDict = dict[str, Any]


def build_error(*, code: str, message: str, request_id: str, trace_id: str) -> JsonDict:
    return {
        "ok": False,
        "error": {
            "code": str(code or "unknown_error"),
            "message": str(message or ""),
        },
        "request_id": str(request_id),
        "trace_id": str(trace_id),
    }
