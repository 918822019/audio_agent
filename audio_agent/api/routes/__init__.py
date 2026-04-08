# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/routes/__init__.py
import sys

from audio_agent.backend.routes import audio_tune
from audio_agent.backend.routes import compat
from audio_agent.backend.routes import frontend
from audio_agent.backend.routes import lifecycle
from audio_agent.backend.routes.registry import include_all_routers
from audio_agent.backend.routes.registry import include_frontend_router


audio_tune_handlers = audio_tune
sys.modules.setdefault(__name__ + ".audio_tune_handlers", audio_tune)

__all__ = [
    "audio_tune",
    "audio_tune_handlers",
    "compat",
    "frontend",
    "include_all_routers",
    "include_frontend_router",
    "lifecycle",
]
