# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/analyze_usage.py
"""兼容层转发：examples/analysis/analyze_usage.py."""

import runpy
import sys
from pathlib import Path


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    target = Path(__file__).resolve().parent / "analysis" / "analyze_usage.py"
    runpy.run_path(str(target), run_name="__main__")
