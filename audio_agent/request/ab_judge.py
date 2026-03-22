"""兼容层：转发到 `audio_agent.extensions.request_tools.ab_judge`。"""

from audio_agent.extensions.request_tools.ab_judge import (
    generate_test_wav,
    run_ab_judge_test,
)

__all__ = ["generate_test_wav", "run_ab_judge_test"]


if __name__ == "__main__":
    run_ab_judge_test()
