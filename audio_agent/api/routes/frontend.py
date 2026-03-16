from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import FileResponse

from audio_agent.api.state import _err


def build_frontend_router(frontend_dir: Path) -> APIRouter:
    router = APIRouter(tags=["frontend"])

    @router.get("/", summary="前端首页", description="返回前端控制台入口页面（frontend/index.html）。")
    async def root_index():
        index_file = frontend_dir / "index.html"
        if index_file.exists():
            return FileResponse(str(index_file))
        return _err("index_not_found", "index not found")

    return router
