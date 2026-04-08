# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/ab_judge_real_call.py
"""兼容层转发：examples/api/ab_judge_real_call.py."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "api" / "ab_judge_real_call.py"
    runpy.run_path(str(target), run_name="__main__")
