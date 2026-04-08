# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/request/run_tune_debug.py
"""调试入口：在 request 兼容层下快速触发一次调音请求。

用法：
    python -m audio_agent.request.run_tune_debug
或：
    python audio_agent/request/run_tune_debug.py
"""

from __future__ import annotations

from audio_agent.extensions.request_tools.audio_tune import test_audio_tune


def main() -> None:
    """执行 `main` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    test_audio_tune()


if __name__ == "__main__":
    main()
