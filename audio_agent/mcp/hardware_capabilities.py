"""兼容层：转发到 `audio_agent.hardware.capabilities`。"""

from audio_agent.hardware.capabilities import get_hardware_capabilities

__all__ = ["get_hardware_capabilities"]
