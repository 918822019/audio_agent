# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/serve_frontend.py
"""兼容层转发：examples/startup/serve_frontend.py."""

import runpy
from pathlib import Path


if __name__ == "__main__":
    target = Path(__file__).resolve().parent / "startup" / "serve_frontend.py"
    runpy.run_path(str(target), run_name="__main__")
