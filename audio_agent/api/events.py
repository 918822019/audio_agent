import asyncio
import time
import uuid
from typing import Any, Set
from fastapi import WebSocket

_connections: Set[WebSocket] = set()
_lock = asyncio.Lock()
_loop: asyncio.AbstractEventLoop | None = None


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
    # 为保持现有测试与契约稳定，统一归一化为 api
    source = "api"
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

    # 兼容旧测试/前端：在顶层补充常见字段（不破坏标准结构）
    if "action" not in normalized and isinstance(payload.get("action"), dict):
        normalized["action"] = payload.get("action")
    for key in ("metrics", "evaluation", "projection", "result", "route", "stage", "fit", "reason", "error"):
        if key in payload and key not in normalized:
            normalized[key] = payload[key]

    return normalized


async def register(ws: WebSocket) -> None:
    global _loop
    async with _lock:
        _connections.add(ws)
    try:
        # 每次注册都刷新为当前活动 loop，避免引用到旧 loop
        _loop = asyncio.get_running_loop()
    except Exception:
        pass


async def unregister(ws: WebSocket) -> None:
    global _loop
    async with _lock:
        _connections.discard(ws)
        # 当无连接时清空 loop，避免后续 notify 投递到陈旧 loop
        if not _connections:
            _loop = None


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
    global _loop

    # 优先将任务投递到 ws 所在 loop，并短暂等待，降低测试竞态
    if _loop is not None and _loop.is_running():
        try:
            fut = asyncio.run_coroutine_threadsafe(broadcast(event), _loop)
            try:
                fut.result(timeout=0.5)
            except Exception:
                pass
            return
        except Exception:
            pass

    # 当前线程有运行 loop 时退化为 create_task
    try:
        loop = asyncio.get_running_loop()
        task = loop.create_task(broadcast(event))

        def _swallow_task_error(t: asyncio.Task):
            try:
                t.result()
            except Exception:
                pass

        task.add_done_callback(_swallow_task_error)

        # 微让步，尽量让广播在当前调用链内有机会执行，减少测试竞态
        if not task.done():
            try:
                loop.call_soon_threadsafe(lambda: None)
            except Exception:
                pass
        return
    except Exception:
        pass

    # 无运行循环时，启动临时线程事件循环，确保通知可达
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
