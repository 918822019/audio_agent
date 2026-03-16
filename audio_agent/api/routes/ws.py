import asyncio

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from audio_agent.api import events as api_events


router = APIRouter(tags=["ws"])


@router.websocket("/ws/agent")
async def ws_agent(ws: WebSocket):
    await ws.accept()
    await api_events.register(ws)
    try:
        while True:
            await asyncio.sleep(1.0)
    except WebSocketDisconnect:
        pass
    finally:
        await api_events.unregister(ws)
