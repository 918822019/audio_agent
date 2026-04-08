# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/run_backend.py
"""兼容层转发：examples/startup/run_backend.py."""

import runpy
import sys
from pathlib import Path


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main() -> None:
    project_root = Path(__file__).resolve().parents[1]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))
    target = Path(__file__).resolve().parent / "startup" / "run_backend.py"
    runpy.run_path(str(target), run_name="__main__")


if __name__ == "__main__":
    main()
