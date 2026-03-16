import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from audio_agent.api import audio_tune
from audio_agent.api.tune import llm_adapter
from audio_agent.api.routes import include_all_routers, include_frontend_router
from audio_agent.api.state import frontend_directory, controller, _rebuild_controller, _record_action
from audio_agent.api.services import tuning_service


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

app = FastAPI(
    title="Audio Agent API",
    description=(
        "Audio Agent 的统一后端服务，提供硬件探测、决策执行、音频调优（Agent）、"
        "A/B 听感评测、实时控制与 WebSocket 事件推送能力。"
    ),
    version="0.1.0",
)
logger = logging.getLogger("audio_agent.api.server")

# 统一路由注册
include_all_routers(app)

# 向后兼容：显式挂载 audio_tune 路由
app.include_router(audio_tune.router)
app.include_router(audio_tune.decision_router)
app.include_router(audio_tune.style_router)
app.include_router(audio_tune.mic_router)

# 向后兼容：为集成测试保留可 monkeypatch 的模块级别名
_run_virtual_test = tuning_service.run_virtual_test
_run_mic_test = tuning_service.run_mic_test
_run_wav_mic_test = tuning_service.run_wav_mic_test

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8009", "http://127.0.0.1:8009"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

frontend_dir = frontend_directory()
if frontend_dir is not None:
    app.mount("/static", StaticFiles(directory=str(frontend_dir), html=True), name="frontend")
    include_frontend_router(app, frontend_dir)


def _parse_cli_args():
    import argparse

    parser = argparse.ArgumentParser(
        prog="audio_agent_api",
        description="Run the Audio Agent FastAPI app with uvicorn (for local debugging).",
    )
    parser.add_argument("--host", "-H", default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--port", "-p", type=int, default=8009, help="Port to bind to")
    parser.add_argument("--reload", action="store_true", help="Enable auto-reload (useful during development)")
    parser.add_argument("--debug", action="store_true", help="Enable debug log level")
    return parser.parse_args()


def main():
    """Entry point to run the FastAPI app using uvicorn so you can start it with
    `python -m audio_agent.api.server` or `python audio_agent/api/server.py`.

    Example:
      python -m audio_agent.api.server --host 0.0.0.0 --port 8009 --reload
    """
    import sys

    args = _parse_cli_args()

    log_level = "debug" if args.debug else "info"

    try:
        import uvicorn
    except Exception:
        print("uvicorn is required to run the server. Install with: pip install 'uvicorn[standard]'", file=sys.stderr)
        sys.exit(1)

    # Use programmatic server so KeyboardInterrupt is handled and you can attach a debugger
    config = uvicorn.Config(app=app, host=args.host, port=args.port, log_level=log_level, reload=args.reload)
    server = uvicorn.Server(config)

    try:
        server.run()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received, shutting down server")
    except Exception:
        logger.exception("Unexpected error while running server")


if __name__ == "__main__":
    main()


