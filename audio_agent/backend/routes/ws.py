import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from audio_agent.observability import events as obs_events


router = APIRouter(tags=["ws"])


@router.websocket("/ws/agent")
async def ws_agent(ws: WebSocket):
    await ws.accept()
    await obs_events.register(ws)

    try:
        while True:
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    finally:
        await obs_events.unregister(ws)


__all__ = ["router", "ws_agent"]
