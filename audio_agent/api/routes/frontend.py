# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/routes/frontend.py
"""兼容层：转发到 `audio_agent.backend.routes.frontend`。"""

from audio_agent.backend.routes.frontend import build_frontend_router


__all__ = ["build_frontend_router"]
