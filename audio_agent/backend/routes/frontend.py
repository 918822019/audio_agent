# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/routes/frontend.py
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

from audio_agent.api.state import _err


# 函数 `build_frontend_router`：自动注释模板，需补充详细说明（Google 风格）。
def build_frontend_router(frontend_dir: Path) -> APIRouter:
    """
    构建前端路由对象。

    参数说明：
    - frontend_dir:
      前端静态目录路径（通常包含 index.html、developer.html、user.html、logs.html 等文件）。

    返回说明：
    - APIRouter:
      包含首页路由 "/" 与独立日志页面路由 "/logs" 的路由对象，供 server 在启动时 include。

    设计意图：
    - 把“前端页面返回逻辑”与 server 主文件解耦，减少入口文件复杂度；
    - 通过参数注入目录，便于测试时传入临时目录。
    """
    router = APIRouter(tags=["frontend"])

    @router.get("/", summary="前端首页", description="返回前端控制台入口页面（frontend/index.html）。")
    async def root_index():
        """执行 `root_index` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return _err("index_not_found", "index not found")

    @router.get("/logs", summary="独立日志页面", description="返回独立日志面板页面（frontend/logs.html）。")
    async def logs_page():
        """执行 `logs_page` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        logs_file = frontend_dir / "logs.html"
        if logs_file.exists():
            return FileResponse(str(logs_file))
        return _err("logs_page_not_found", "logs page not found")

    return router
