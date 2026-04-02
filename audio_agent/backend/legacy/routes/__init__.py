"""Legacy transport routes."""

from fastapi import FastAPI

from audio_agent.backend.legacy.routes.compat import router as compat_router


def include_legacy_routers(app: FastAPI) -> None:
    app.include_router(compat_router)


__all__ = ["compat_router", "include_legacy_routers"]
