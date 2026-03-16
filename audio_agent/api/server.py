import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from audio_agent.api import audio_tune
from audio_agent.api.routes import include_all_routers, include_frontend_router
from audio_agent.api.state import (
    frontend_directory,
    controller,
    _rebuild_controller,
    _record_action,
)
from audio_agent.api.services import tuning_service


def _configure_logging() -> None:
    level_name = str(os.environ.get("AUDIO_AGENT_LOG_LEVEL", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)

    # 避免重复添加 handler（如 reload / 测试重复导入）
    if getattr(root, "_audio_agent_logging_configured", False):
        return

    log_format = (
        "%(asctime)s | %(levelname)s | %(name)s | "
        "request_id=%(request_id)s trace_id=%(trace_id)s | %(message)s"
    )

    class _TraceContextFilter(logging.Filter):
        def filter(self, record: logging.LogRecord) -> bool:
            if not hasattr(record, "request_id"):
                record.request_id = "-"
            if not hasattr(record, "trace_id"):
                record.trace_id = "-"
            return True

    formatter = logging.Formatter(log_format)

    # Console
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(_TraceContextFilter())
    root.addHandler(stream_handler)

    # File (daily rotate)
    log_dir = Path(os.environ.get("AUDIO_AGENT_LOG_DIR", "logs")).resolve()
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / os.environ.get("AUDIO_AGENT_LOG_FILE", "audio_agent.log")

    file_handler = TimedRotatingFileHandler(
        filename=str(log_file),
        when="midnight",
        interval=1,
        backupCount=int(os.environ.get("AUDIO_AGENT_LOG_BACKUP_DAYS", "14")),
        encoding="utf-8",
    )
    file_handler.setLevel(level)
    file_handler.setFormatter(formatter)
    file_handler.addFilter(_TraceContextFilter())
    root.addHandler(file_handler)

    root._audio_agent_logging_configured = True  # type: ignore[attr-defined]
    logging.getLogger("audio_agent.api.server").info(
        "logging_configured level=%s log_file=%s", level_name, str(log_file)
    )


def _not_implemented_service(name: str):
    def _fn(*args, **kwargs):
        return {
            "ok": False,
            "error": f"{name}_not_implemented",
            "message": f"{name} is not implemented in audio_agent.api.services.tuning_service",
        }

    return _fn


_configure_logging()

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
_run_virtual_test = getattr(
    tuning_service, "run_virtual_test", _not_implemented_service("run_virtual_test")
)
_run_mic_test = getattr(
    tuning_service, "run_mic_test", _not_implemented_service("run_mic_test")
)
_run_wav_mic_test = getattr(
    tuning_service, "run_wav_mic_test", _not_implemented_service("run_wav_mic_test")
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8009", "http://127.0.0.1:8009"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

frontend_dir = frontend_directory()
if frontend_dir is not None:
    app.mount(
        "/static", StaticFiles(directory=str(frontend_dir), html=True), name="frontend"
    )
    include_frontend_router(app, frontend_dir)


def _parse_cli_args():
    import argparse

    parser = argparse.ArgumentParser(
        prog="audio_agent_api",
        description="Run the Audio Agent FastAPI app with uvicorn (for local debugging).",
    )
    parser.add_argument("--host", "-H", default="127.0.0.1", help="Host to bind to")
    parser.add_argument("--port", "-p", type=int, default=8009, help="Port to bind to")
    parser.add_argument(
        "--reload", action="store_true", help="Enable auto-reload (useful during development)"
    )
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

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    log_level = "debug" if args.debug else "info"

    try:
        import uvicorn
    except Exception:
        print(
            "uvicorn is required to run the server. Install with: pip install 'uvicorn[standard]'",
            file=sys.stderr,
        )
        sys.exit(1)

    # Use programmatic server so KeyboardInterrupt is handled and you can attach a debugger
    config = uvicorn.Config(
        app=app, host=args.host, port=args.port, log_level=log_level, reload=args.reload
    )
    server = uvicorn.Server(config)

    try:
        server.run()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received, shutting down server")
    except Exception:
        logger.exception("Unexpected error while running server")


if __name__ == "__main__":
    main()
