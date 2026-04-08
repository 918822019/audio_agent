# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/startup/run_app.py
"""示例：使用应用层启动与停止（极简）。"""

import sys
from pathlib import Path


# 函数 `_ensure_project_root_on_path`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    from audio_agent.app import create_application

    app = create_application()
    app.start()
    app.stop()


if __name__ == "__main__":
    main()
