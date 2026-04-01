"""调试入口：在 request 兼容层下快速触发一次调音请求。

用法：
    python -m audio_agent.request.run_tune_debug
或：
    python audio_agent/request/run_tune_debug.py
"""

from __future__ import annotations

from audio_agent.extensions.request_tools.audio_tune import test_audio_tune


def main() -> None:
    test_audio_tune()


if __name__ == "__main__":
    main()
