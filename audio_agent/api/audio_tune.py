"""兼容层：转发到 `audio_agent.api.routes.audio_tune`。"""

from audio_agent.api.routes.audio_tune import audio_ab_judge_endpoint
from audio_agent.api.routes.audio_tune import audio_tune_endpoint
from audio_agent.api.routes.audio_tune import decision_router
from audio_agent.api.routes.audio_tune import mic_router
from audio_agent.api.routes.audio_tune import router
from audio_agent.api.routes.audio_tune import style_router

__all__ = [
    "router",
    "decision_router",
    "style_router",
    "mic_router",
    "audio_tune_endpoint",
    "audio_ab_judge_endpoint",
]
