from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

from audio_agent.api.state import _err


def build_frontend_router(frontend_dir: Path) -> APIRouter:
    """
    构建前端路由对象。

    参数说明：
    - frontend_dir:
      前端静态目录路径（通常包含 index.html、developer.html、user.html 等文件）。

    返回说明：
    - APIRouter:
      包含首页路由 "/" 的路由对象，供 server 在启动时 include。

    设计意图：
    - 把“首页文件返回逻辑”与 server 主文件解耦，减少入口文件复杂度；
    - 通过参数注入目录，便于测试时传入临时目录。
    """
    # router:
    # - 路由容器对象；
    # - tags=["frontend"] 让文档中该路由归类到 frontend 分组。
    router = APIRouter(tags=["frontend"])

    @router.get("/", summary="前端首页", description="返回前端控制台入口页面（frontend/index.html）。")
    async def root_index():
        """
        前端首页接口。

        变量说明：
        - index_file:
          目标首页文件路径（frontend_dir / "index.html"）。

        返回说明：
        - 文件存在：返回 FileResponse，浏览器直接渲染页面；
        - 文件缺失：返回统一错误结构 _err("index_not_found", ...)。
        """
        # 组合首页路径：
        # - frontend_dir 来自 build_frontend_router 的参数；
        # - 这里固定拼接 index.html 作为根路由返回文件。
        index_file = frontend_dir / "index.html"

        # 若文件存在，直接返回文件响应。
        if index_file.exists():
            return FileResponse(str(index_file))

        # 若文件不存在，返回统一错误对象，便于前端识别并提示。
        return _err("index_not_found", "index not found")

    return router
