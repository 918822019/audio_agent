"""兼容层：转发到 `audio_agent.backend.routes.frontend`。"""

from audio_agent.backend.routes.frontend import build_frontend_router


__all__ = ["build_frontend_router"]
