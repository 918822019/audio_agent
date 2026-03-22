"""示例：使用应用层启动与停止（极简）。"""

import sys
from pathlib import Path


def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


def main():
    from audio_agent.app import create_application

    app = create_application()
    app.start()
    app.stop()


if __name__ == "__main__":
    main()
