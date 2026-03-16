import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from audio_agent.api import audio_tune
from audio_agent.api.tune import llm_adapter
from audio_agent.api.routes import include_all_routers, include_frontend_router
from audio_agent.api.state import frontend_directory, controller, _rebuild_controller, _record_action
from audio_agent.api.services import tuning_service


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

app = FastAPI(
    title="Audio Agent API",
    description=(
        "Audio Agent 的统一后端服务，提供硬件探测、决策执行、音频调优（Agent）、"
        "A/B 听感评测、实时控制与 WebSocket 事件推送能力。"
    ),
    version="0.1.0",
)
logger = logging.getLogger("audio_agent.api.server")

# 统一路由注册
include_all_routers(app)

# 向后兼容：显式挂载 audio_tune 路由
app.include_router(audio_tune.router)
app.include_router(audio_tune.decision_router)
app.include_router(audio_tune.style_router)
app.include_router(audio_tune.mic_router)

# 向后兼容：为集成测试保留可 monkeypatch 的模块级别名
_run_virtual_test = tuning_service.run_virtual_test
_run_mic_test = tuning_service.run_mic_test
_run_wav_mic_test = tuning_service.run_wav_mic_test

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
