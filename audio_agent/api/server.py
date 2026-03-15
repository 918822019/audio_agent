import asyncio
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from audio_agent.api import events as api_events
from audio_agent.api import audio_tune
from audio_agent.api.state import frontend_directory
from audio_agent.api.routes.lifecycle import router as lifecycle_router


app = FastAPI(
    title="Audio Agent API",
    description=(
        "Audio Agent 的统一后端服务，提供硬件探测、决策执行、音频调优（Agent）、"
        "A/B 听感评测、实时控制与 WebSocket 事件推送能力。"
    ),
    version="0.1.0",
)
logger = logging.getLogger("audio_agent.api.server")

app.include_router(audio_tune.router, prefix="/api")
app.include_router(lifecycle_router)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

frontend_dir = frontend_directory()
if frontend_dir is not None:
    app.mount("/static", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")

    @app.get("/", summary="前端首页", description="返回前端控制台入口页面（frontend/index.html）。", tags=["frontend"])
    async def root_index():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return {"ok": False, "error": "index not found"}


@app.websocket("/ws/agent")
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
