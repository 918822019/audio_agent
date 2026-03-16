import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from audio_agent.api import audio_tune
from audio_agent.api.tune import llm_adapter
from audio_agent.api.routes import include_all_routers, include_frontend_router
from audio_agent.api.state import frontend_directory


app = FastAPI(
    title="Audio Agent API",
    description=(
        "Audio Agent 的统一后端服务，提供硬件探测、决策执行、音频调优（Agent）、"
        "A/B 听感评测、实时控制与 WebSocket 事件推送能力。"
    ),
    version="0.1.0",
)
logger = logging.getLogger("audio_agent.api.server")

# 统一路由注册（P0-1: 入口瘦身）
include_all_routers(app)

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
    include_frontend_router(app, frontend_dir)
