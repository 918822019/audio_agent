"""兼容层：转发到 `audio_agent.backend.routes.lifecycle`。"""

from audio_agent.backend.routes.lifecycle import router


__all__ = ["router"]
