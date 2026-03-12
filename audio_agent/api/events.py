import asyncio
from typing import Any, Set
from fastapi import WebSocket

_connections: Set[WebSocket] = set()
_lock = asyncio.Lock()


async def register(ws: WebSocket) -> None:
    async with _lock:
        _connections.add(ws)


async def unregister(ws: WebSocket) -> None:
    async with _lock:
        _connections.discard(ws)


async def broadcast(event: Any) -> None:
    """Broadcast a JSON-serializable event to all connected websockets."""
    async with _lock:
        conns = list(_connections)
    dead = []
    for ws in conns:
        try:
            await ws.send_json(event)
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
        # if no running loop, this will raise; ignore in that case
        loop.create_task(broadcast(event))
    except RuntimeError:
        # no event loop in current thread; ignore
        pass
