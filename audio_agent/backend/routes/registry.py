# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/routes/registry.py
import sys
from pathlib import Path

from fastapi import FastAPI

from audio_agent.backend.legacy.routes import include_legacy_routers

from . import audio_tune
from .frontend import build_frontend_router
from .lifecycle import router as lifecycle_router
from .ws import router as ws_router


audio_tune_handlers = audio_tune
sys.modules.setdefault(__name__ + ".audio_tune_handlers", audio_tune)


def include_all_routers(app: FastAPI) -> None:
    """执行 `include_all_routers` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        app (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    app.include_router(audio_tune.router, prefix="/api")
    app.include_router(audio_tune.router)
    app.include_router(lifecycle_router)
    app.include_router(ws_router)
    include_legacy_routers(app)


def include_frontend_router(app: FastAPI, frontend_dir: Path) -> None:
    """执行 `include_frontend_router` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        app (Any): 参数说明。
        frontend_dir (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    app.include_router(build_frontend_router(frontend_dir))


__all__ = [
    "audio_tune_handlers",
    "include_all_routers",
    "include_frontend_router",
]
