"""兼容层：转发到 `audio_agent.extensions.request_tools.audio_tune`。"""

from audio_agent.extensions.request_tools.audio_tune import test_audio_tune

__all__ = ["test_audio_tune"]


if __name__ == "__main__":
    test_audio_tune()
