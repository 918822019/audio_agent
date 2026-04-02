"""统一推荐的后端启动入口（P1-3）。

这是项目当前唯一推荐的本地开发启动方式：
    python examples/run_backend.py

启动后访问：
    http://127.0.0.1:9000/

说明：
- 已同时提供 API 与前端静态页面（frontend 挂载由 audio_agent.backend.server 处理）。
- 其它脚本（如 run_app.py / serve_frontend.py）仅用于特定调试或演示场景，不作为默认启动方式。
"""

import sys
from pathlib import Path

import uvicorn


def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


def main() -> None:
    _ensure_project_root_on_path()
    uvicorn.run(
        "audio_agent.backend.server:app",
        host="127.0.0.1",
        port=9000,
        log_level="info",
    )


if __name__ == "__main__":
    main()
