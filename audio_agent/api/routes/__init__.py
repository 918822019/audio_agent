from fastapi import FastAPI
from pathlib import Path

from audio_agent.api import audio_tune
from audio_agent.api.routes.frontend import build_frontend_router
from audio_agent.api.routes.lifecycle import router as lifecycle_router
from audio_agent.api.routes.ws import router as ws_router


def include_all_routers(app: FastAPI) -> None:
    """
    统一注册 API 路由。

    设计目的：
    - 将 server.py 中的路由挂载细节收敛到单点，降低入口文件复杂度；
    - 后续新增路由时，只需在此文件补充 include_router；
    - 保持对外路径与行为不变（兼容现有前端与测试）。

    兼容策略：
    - 主入口统一走 /api 前缀；
    - 同时保留 /audio/* 旧路径兼容，避免历史客户端出现 404。
    """
    app.include_router(audio_tune.router, prefix="/api")
    # 兼容旧客户端：允许直接访问 /audio/*
    app.include_router(audio_tune.router)

    app.include_router(audio_tune.decision_router, prefix="/api")
    app.include_router(audio_tune.style_router, prefix="/api")
    app.include_router(audio_tune.mic_router, prefix="/api")
    app.include_router(lifecycle_router)
    app.include_router(ws_router)


def include_frontend_router(app: FastAPI, frontend_dir: Path) -> None:
    app.include_router(build_frontend_router(frontend_dir))
