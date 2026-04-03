"""兼容 shim：真实实现已迁到 `audio_agent.agent.tuning.payloads`。"""

from audio_agent.agent.tuning.payloads import JsonDict
from audio_agent.agent.tuning.payloads import build_agent_tune_success_out
from audio_agent.agent.tuning.payloads import build_error_out

__all__ = [
    "JsonDict",
    "build_error_out",
    "build_agent_tune_success_out",
]
