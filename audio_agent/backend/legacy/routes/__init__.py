# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/legacy/routes/__init__.py
"""Legacy transport routes."""

from fastapi import FastAPI

from audio_agent.backend.legacy.routes.compat import router as compat_router


def include_legacy_routers(app: FastAPI) -> None:
    """执行 `include_legacy_routers` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        app (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    app.include_router(compat_router)


__all__ = ["compat_router", "include_legacy_routers"]
