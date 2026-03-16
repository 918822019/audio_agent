import asyncio
import logging
import time
import uuid
from contextvars import ContextVar
from typing import Any, Set
from fastapi import WebSocket

_connections: Set[WebSocket] = set()
_lock = asyncio.Lock()
_loop: asyncio.AbstractEventLoop | None = None
logger = logging.getLogger("audio_agent.api.events")

_trace_request_id_var: ContextVar[str] = ContextVar("trace_request_id", default="")
_trace_trace_id_var: ContextVar[str] = ContextVar("trace_trace_id", default="")
_trace_seq_var: ContextVar[int] = ContextVar("trace_seq", default=0)

_TRACE_DEFAULT_MAX_DEPTH = 6
_TRACE_DEFAULT_MAX_ITEMS = 64
_TRACE_DEFAULT_MAX_STR = 1000


def set_trace_context(request_id: str | None, trace_id: str | None) -> None:
    _trace_request_id_var.set(str(request_id or "").strip())
    _trace_trace_id_var.set(str(trace_id or "").strip())
    _trace_seq_var.set(0)


def get_trace_context() -> tuple[str, str]:
    return _trace_request_id_var.get(), _trace_trace_id_var.get()


def next_trace_seq() -> int:
    seq = int(_trace_seq_var.get())
    seq += 1
    _trace_seq_var.set(seq)
    return seq


def clear_trace_context() -> None:
    _trace_request_id_var.set("")
    _trace_trace_id_var.set("")
    _trace_seq_var.set(0)


def summarize_for_trace(
    value: Any,
    *,
    max_depth: int = _TRACE_DEFAULT_MAX_DEPTH,
    max_items: int = _TRACE_DEFAULT_MAX_ITEMS,
    max_str_len: int = _TRACE_DEFAULT_MAX_STR,
) -> Any:
    if max_depth <= 0:
        return str(type(value).__name__)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        s = value.strip()
        return s if len(s) <= max_str_len else (s[:max_str_len] + "…")
    if isinstance(value, bytes):
        return {"type": "bytes", "len": len(value)}
    if isinstance(value, (list, tuple)):
        items = [
            summarize_for_trace(
                v,
                max_depth=max_depth - 1,
                max_items=max_items,
                max_str_len=max_str_len,
            )
            for v in list(value)[:max_items]
        ]
        out: dict[str, Any] = {"type": type(value).__name__, "len": len(value), "items": items}
        if len(value) > max_items:
            out["truncated"] = True
        return out
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        idx = 0
        for k, v in value.items():
            if idx >= max_items:
                out["__truncated__"] = True
                break
            out[str(k)] = summarize_for_trace(
                v,
                max_depth=max_depth - 1,
                max_items=max_items,
                max_str_len=max_str_len,
            )
            idx += 1
        return out
    return str(value)


def _stable_event_id(request_id: str, trace_id: str, seq: int, event_type: str) -> str:
    return f"{request_id}:{trace_id}:{seq}:{event_type}"


def build_trace_event(
    *,
    event_type: str = "trace_span",
    request_id: str,
    trace_id: str,
    source: str,
    span: str,
    stage: str,
    status: str,
    kind: str = "internal",
    parent_span: str = "",
    elapsed_ms: float | None = None,
    fields: dict[str, Any] | None = None,
    io: dict[str, Any] | None = None,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    payload: dict[str, Any] = {
        "span": span,
        "stage": stage,
        "status": status,
        "kind": kind,
    }
    if parent_span:
        payload["parent_span"] = parent_span
    if elapsed_ms is not None:
        payload["elapsed_ms"] = round(float(elapsed_ms), 2)
    if isinstance(fields, dict) and fields:
        payload["fields"] = fields
    if isinstance(io, dict) and io:
        payload["io"] = io

    event: dict[str, Any] = {
        "event_type": event_type,
        "request_id": str(request_id),
        "trace_id": str(trace_id),
        "source": str(source),
        "span": str(span),
        "parent_span": str(parent_span or ""),
        "stage": str(stage),
        "status": str(status),
        "kind": str(kind),
        "elapsed_ms": payload.get("elapsed_ms"),
        "io": payload.get("io", {}),
        "payload": payload,
    }
    if isinstance(trace, dict) and trace:
        event["trace"] = trace
    return event


def _coerce_event_raw(event: Any) -> dict:
    if isinstance(event, dict):
        return dict(event)
    return {"payload": event}


def _extract_payload(raw: dict) -> dict:
    if "payload" in raw and isinstance(raw.get("payload"), dict):
        return raw.get("payload") or {}
    return {
        k: v
        for k, v in raw.items()
        if k
        not in {
            "event_type",
            "type",
            "ts",
            "request_id",
            "trace_id",
            "source",
            "span",
            "stage",
            "status",
            "elapsed_ms",
            "seq",
            "parent_span",
            "kind",
            "io",
            "trace",
            "event_id",
        }
    }


def _mirror_legacy_fields(normalized: dict, payload: dict) -> None:
    if "action" not in normalized and isinstance(payload.get("action"), dict):
        normalized["action"] = payload.get("action")

    for key in (
        "metrics",
        "evaluation",
        "projection",
        "result",
        "route",
        "stage",
        "fit",
        "reason",
        "error",
        "span",
        "status",
        "elapsed_ms",
    ):
        if key in payload and key not in normalized:
            normalized[key] = payload[key]


def _normalize_event(event: Any) -> dict:
    now_ts = time.time()
    raw = _coerce_event_raw(event)

    ctx_req, ctx_trace = get_trace_context()

    event_type = raw.get("event_type") or raw.get("type") or "unknown_event"
    request_id = raw.get("request_id") or ctx_req or uuid.uuid4().hex
    trace_id = raw.get("trace_id") or ctx_trace or request_id
    source = raw.get("source") or "api"
    ts = raw.get("ts", now_ts)

    payload = _extract_payload(raw)

    io_payload = raw.get("io")
    if not isinstance(io_payload, dict):
        io_payload = payload.get("io") if isinstance(payload.get("io"), dict) else {}

    trace_block = raw.get("trace")
    if not isinstance(trace_block, dict):
        trace_block = {}

    seq = raw.get("seq")
    if seq is None:
        seq = next_trace_seq()

    event_id = raw.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        event_id = _stable_event_id(str(request_id), str(trace_id), int(seq), str(event_type))

    normalized = {
        "event_id": event_id,
        "event_type": str(event_type),
        "type": str(event_type),
        "ts": float(ts),
        "request_id": str(request_id),
        "trace_id": str(trace_id),
        "source": str(source),
        "payload": payload,
        "io": io_payload or {},
        "span": str(raw.get("span") or payload.get("span") or ""),
        "parent_span": str(raw.get("parent_span") or payload.get("parent_span") or ""),
        "stage": str(raw.get("stage") or payload.get("stage") or ""),
        "status": str(raw.get("status") or payload.get("status") or ""),
        "kind": str(raw.get("kind") or payload.get("kind") or ""),
        "seq": int(seq),
        "elapsed_ms": payload.get("elapsed_ms", raw.get("elapsed_ms")),
        "trace": {
            "seq": int(seq),
            "ts_ms": int(float(ts) * 1000),
            "root_span": str(trace_block.get("root_span") or ""),
            "depth": int(trace_block.get("depth", 0) or 0),
            "component": str(trace_block.get("component") or source),
        },
    }

    _mirror_legacy_fields(normalized, payload)
    return normalized


async def register(ws: WebSocket) -> None:
    global _loop
    async with _lock:
        _connections.add(ws)
    try:
        _loop = asyncio.get_running_loop()
    except Exception:
        pass


async def unregister(ws: WebSocket) -> None:
    global _loop
    async with _lock:
        _connections.discard(ws)
        if not _connections:
            _loop = None


async def broadcast(event: Any) -> None:
    normalized = event if isinstance(event, dict) and "event_type" in event and "trace_id" in event else _normalize_event(event)

    async with _lock:
        conns = list(_connections)

    dead = []
    for ws in conns:
        try:
            await ws.send_json(normalized)
        except Exception:
            dead.append(ws)

    if dead:
        async with _lock:
            for d in dead:
                _connections.discard(d)


def _try_notify_on_registered_loop(event: Any) -> bool:
    global _loop
    if _loop is None or not _loop.is_running():
        return False
    try:
        fut = asyncio.run_coroutine_threadsafe(broadcast(event), _loop)
        try:
            fut.result(timeout=0.5)
        except Exception:
            pass
        return True
    except Exception:
        return False


def _try_notify_on_current_loop(event: Any) -> bool:
    try:
        loop = asyncio.get_running_loop()
    except Exception:
        return False

    task = loop.create_task(broadcast(event))

    def _swallow_task_error(t: asyncio.Task):
        try:
            t.result()
        except Exception:
            pass

    task.add_done_callback(_swallow_task_error)

    if not task.done():
        try:
            loop.call_soon_threadsafe(lambda: None)
        except Exception:
            pass
    return True


def _notify_via_background_thread(event: Any) -> None:
    def _run_in_thread():
        try:
            asyncio.run(broadcast(event))
        except Exception:
            pass

    try:
        import threading

        t = threading.Thread(target=_run_in_thread, daemon=True)
        t.start()
        t.join(timeout=0.5)
    except Exception:
        pass


def notify(event: Any) -> None:
    normalized = _normalize_event(event)

    payload_obj = normalized.get("payload") or {}
    io_obj = normalized.get("io") or {}
    trace_obj = normalized.get("trace") or {}

    payload_summary = summarize_for_trace(payload_obj)
    io_summary = summarize_for_trace(io_obj)

    # 1) 结构化主日志（单行，便于 grep / Loki / ELK 检索）
    logger.info(
        "trace_event event_id=%s event_type=%s span=%s parent_span=%s stage=%s status=%s kind=%s seq=%s elapsed_ms=%s source=%s ts=%s trace_root=%s trace_depth=%s trace_component=%s request_id=%s trace_id=%s io=%s payload=%s",
        normalized.get("event_id"),
        normalized.get("event_type"),
        normalized.get("span") or "-",
        normalized.get("parent_span") or "-",
        normalized.get("stage") or "-",
        normalized.get("status") or "-",
        normalized.get("kind") or "-",
        normalized.get("seq") if normalized.get("seq") is not None else "-",
        normalized.get("elapsed_ms"),
        normalized.get("source") or "-",
        normalized.get("ts"),
        trace_obj.get("root_span") or "-",
        trace_obj.get("depth"),
        trace_obj.get("component") or "-",
        normalized.get("request_id"),
        normalized.get("trace_id"),
        io_summary,
        payload_summary,
        extra={
            "request_id": normalized.get("request_id"),
            "trace_id": normalized.get("trace_id"),
        },
    )

    # 2) 详细分解日志（多行，观察完整链路字段）
    logger.info(
        "trace_event_detail event_id=%s payload_fields=%s io_fields=%s payload_raw=%s io_raw=%s trace_raw=%s",
        normalized.get("event_id"),
        list(payload_obj.keys()) if isinstance(payload_obj, dict) else [],
        list(io_obj.keys()) if isinstance(io_obj, dict) else [],
        payload_obj,
        io_obj,
        trace_obj,
        extra={
            "request_id": normalized.get("request_id"),
            "trace_id": normalized.get("trace_id"),
        },
    )

    if _try_notify_on_registered_loop(normalized):
        return
    if _try_notify_on_current_loop(normalized):
        return
    _notify_via_background_thread(normalized)
