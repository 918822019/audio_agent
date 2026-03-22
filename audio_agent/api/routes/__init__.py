from fastapi import FastAPI
from pathlib import Path

from audio_agent.api.routes import audio_tune
from audio_agent.api.routes.frontend import build_frontend_router
from audio_agent.api.routes.lifecycle import router as lifecycle_router
from audio_agent.api.routes.ws import router as ws_router
from audio_agent.api.routes.compat import router as compat_router


def include_all_routers(app: FastAPI) -> None:
    """
    统一注册 API 路由。

    变量/对象作用说明：
    - app:
      FastAPI 应用实例。所有路由最终都挂载到这个对象上。

    设计目的：
    - 将 server.py 中的路由挂载细节收敛到单点，降低入口文件复杂度；
    - 后续新增路由时，只需在此文件补充 include_router；
    - 保持对外路径与行为不变（兼容现有前端与测试）。

    兼容策略说明（关键）：
    - 主入口统一走 /api 前缀；
    - 同时保留无前缀的 audio_tune.router（历史路径兼容）。
    """
    # 主路径：/api/audio/tune、/api/audio/ab_judge 等
    app.include_router(audio_tune.router, prefix="/api")

    # 兼容旧客户端：允许直接访问 /audio/tune、/ab_judge 等
    app.include_router(audio_tune.router)

    # 其他子路由按 /api 前缀挂载
    app.include_router(audio_tune.decision_router, prefix="/api")
    app.include_router(audio_tune.style_router, prefix="/api")
    app.include_router(audio_tune.mic_router, prefix="/api")

    # 生命周期路由（/api/start /api/stop /api/status /api/logs ...）
    app.include_router(lifecycle_router)

    # WebSocket 路由（/ws/agent）
    app.include_router(ws_router)

    # 兼容测试路由
    app.include_router(compat_router)


def include_frontend_router(app: FastAPI, frontend_dir: Path) -> None:
    """
    注册前端首页路由。

    参数说明：
    - app:
      FastAPI 应用实例。
    - frontend_dir:
      前端静态目录路径。用于构造 "/" 首页返回文件。

    备注：
    - 这里只注册首页路由；
    - /static 的静态资源挂载在 server.py 中完成。
    """
    app.include_router(build_frontend_router(frontend_dir))
