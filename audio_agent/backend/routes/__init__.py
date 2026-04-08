# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/routes/__init__.py
"""Canonical backend transport routes."""

from audio_agent.backend.routes.registry import include_all_routers
from audio_agent.backend.routes.registry import include_frontend_router
from audio_agent.backend.routes.registry import audio_tune_handlers
from audio_agent.backend.routes.ws import router as ws_router
from audio_agent.backend.routes.ws import ws_agent


__all__ = [
    "audio_tune_handlers",
    "include_all_routers",
    "include_frontend_router",
    "ws_agent",
    "ws_router",
]
