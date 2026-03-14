import asyncio
import time
import uuid
from typing import Any, Set
from fastapi import WebSocket

_connections: Set[WebSocket] = set()
_lock = asyncio.Lock()


def _normalize_event(event: Any) -> dict:
    """将任意事件归一化为统一结构：
    event_type / ts / request_id / trace_id / source / payload
    并兼容旧字段 type。
    """
    now_ts = time.time()

    if isinstance(event, dict):
        raw = dict(event)
    else:
        raw = {"payload": event}

    event_type = raw.get("event_type") or raw.get("type") or "unknown_event"
    request_id = raw.get("request_id") or uuid.uuid4().hex
    trace_id = raw.get("trace_id") or request_id
    source = raw.get("source") or "api"
    ts = raw.get("ts", now_ts)

    if "payload" in raw and isinstance(raw.get("payload"), dict):
        payload = raw.get("payload") or {}
    else:
        payload = {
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
            }
        }

    normalized = {
        "event_type": str(event_type),
        "type": str(event_type),  # 兼容旧前端
        "ts": float(ts),
        "request_id": str(request_id),
        "trace_id": str(trace_id),
        "source": str(source),
        "payload": payload,
    }
    return normalized


async def register(ws: WebSocket) -> None:
    async with _lock:
        _connections.add(ws)


async def unregister(ws: WebSocket) -> None:
    async with _lock:
        _connections.discard(ws)


async def broadcast(event: Any) -> None:
    """Broadcast a JSON-serializable event to all connected websockets."""
    normalized = _normalize_event(event)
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


def notify(event: Any) -> None:
    """Schedule an async broadcast of the event. Safe to call from sync code."""
    try:
        loop = asyncio.get_event_loop()
        loop.create_task(broadcast(event))
    except RuntimeError:
        pass
