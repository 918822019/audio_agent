"""统一推荐的后端启动入口（P1-3）。

这是项目当前唯一推荐的本地开发启动方式：
    python examples/run_backend.py

启动后访问：
    http://127.0.0.1:9000/

说明：
- 已同时提供 API 与前端静态页面（frontend 挂载由 audio_agent.api.server 处理）。
- 其它脚本（如 run_app.py / serve_frontend.py）仅用于特定调试或演示场景，不作为默认启动方式。
"""

import uvicorn


def main() -> None:
    uvicorn.run(
        "audio_agent.api.server:app",
        host="127.0.0.1",
        port=9000,
        log_level="info",
    )


if __name__ == "__main__":
    main()
