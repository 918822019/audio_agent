import logging
from logging.handlers import TimedRotatingFileHandler
import os
import sys
from pathlib import Path

# 兼容“python audio_agent/api/server.py”直跑方式：
# 当以脚本路径执行时，sys.path[0] 通常是 audio_agent/api，
# 会导致 `import audio_agent...` 失败。这里将项目根目录补入 sys.path。
if __package__ is None or __package__ == "":
    _this_file = Path(__file__).resolve()
    _project_root = _this_file.parents[2]  # .../<repo_root>
    if str(_project_root) not in sys.path:
        sys.path.insert(0, str(_project_root))

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from audio_agent.api.routes import include_all_routers, include_frontend_router
from audio_agent.api.routes import audio_tune
from audio_agent.api.state import (
    frontend_directory,
    controller,
    _state,
    _record_action,
    _rebuild_controller,
    _err,
)
from audio_agent.api.services.tuning import service as tuning_service
from audio_agent.api.tune import llm_adapter


def _ensure_log_file_ready(file_path: Path) -> None:
    """
    确保日志文件可写（目录存在 + 文件存在）。
    若失败，打印到 stderr，避免静默。
    """
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        if not file_path.exists():
            file_path.touch(exist_ok=True)
    except Exception as e:
        print(
            f"[audio_agent][logging] failed to prepare log file: {file_path} error={e}",
            file=sys.stderr,
        )


def _configure_logging() -> None:
    """
    配置全局日志系统（控制台 + 分层文件）：
    - 控制台：所有日志；
    - logs/backend_app.log：后端通用日志（排除 LLM 与 trace 事件明细）；
    - logs/llm_calls.log：大模型调用日志（tuning_llm + llm_adapter）；
    - logs/trace_events.log：链路追踪与事件总线日志（api.events）。
    """
    level_name = str(os.environ.get("AUDIO_AGENT_LOG_LEVEL", "INFO")).upper()
    level = getattr(logging, level_name, logging.INFO)

    root = logging.getLogger()
    root.setLevel(level)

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

    class _PrefixOnlyFilter(logging.Filter):
        def __init__(self, prefixes: tuple[str, ...]):
            super().__init__()
            self._prefixes = prefixes

        def filter(self, record: logging.LogRecord) -> bool:
            name = str(getattr(record, "name", "") or "")
            return any(name.startswith(prefix) for prefix in self._prefixes)

    class _PrefixExcludeFilter(logging.Filter):
        def __init__(self, prefixes: tuple[str, ...]):
            super().__init__()
            self._prefixes = prefixes

        def filter(self, record: logging.LogRecord) -> bool:
            name = str(getattr(record, "name", "") or "")
            return not any(name.startswith(prefix) for prefix in self._prefixes)

    formatter = logging.Formatter(log_format)
    trace_filter = _TraceContextFilter()

    # 控制台（保留全量）
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(trace_filter)
    root.addHandler(stream_handler)

    log_dir = Path(os.environ.get("AUDIO_AGENT_LOG_DIR", "logs")).resolve()
    log_dir.mkdir(parents=True, exist_ok=True)

    backup_days = int(os.environ.get("AUDIO_AGENT_LOG_BACKUP_DAYS", "14"))

    # 文件名默认值改为“见名知意”
    backend_log_file = log_dir / os.environ.get(
        "AUDIO_AGENT_BACKEND_LOG_FILE", "backend_app.log"
    )
    llm_log_file = log_dir / os.environ.get("AUDIO_AGENT_LLM_LOG_FILE", "llm_calls.log")
    trace_log_file = log_dir / os.environ.get(
        "AUDIO_AGENT_TRACE_LOG_FILE", "trace_events.log"
    )

    # 强制确保日志文件存在（即使暂时没有日志写入，也会先创建空文件）
    _ensure_log_file_ready(backend_log_file)
    _ensure_log_file_ready(llm_log_file)
    _ensure_log_file_ready(trace_log_file)

    llm_prefixes = (
        "audio_agent.api.services.tuning_llm",
        "audio_agent.api.tune.llm_adapter",
    )
    trace_prefixes = ("audio_agent.api.events",)

    # 后端通用日志（排除 LLM + trace）
    backend_handler = TimedRotatingFileHandler(
        filename=str(backend_log_file),
        when="midnight",
        interval=1,
        backupCount=backup_days,
        encoding="utf-8",
    )
    backend_handler.setLevel(level)
    backend_handler.setFormatter(formatter)
    backend_handler.addFilter(trace_filter)
    backend_handler.addFilter(_PrefixExcludeFilter(llm_prefixes + trace_prefixes))
    root.addHandler(backend_handler)

    # LLM 调用日志
    llm_handler = TimedRotatingFileHandler(
        filename=str(llm_log_file),
        when="midnight",
        interval=1,
        backupCount=backup_days,
        encoding="utf-8",
    )
    llm_handler.setLevel(level)
    llm_handler.setFormatter(formatter)
    llm_handler.addFilter(trace_filter)
    llm_handler.addFilter(_PrefixOnlyFilter(llm_prefixes))
    root.addHandler(llm_handler)

    # trace / 事件总线日志
    trace_handler = TimedRotatingFileHandler(
        filename=str(trace_log_file),
        when="midnight",
        interval=1,
        backupCount=backup_days,
        encoding="utf-8",
    )
    trace_handler.setLevel(level)
    trace_handler.setFormatter(formatter)
    trace_handler.addFilter(trace_filter)
    trace_handler.addFilter(_PrefixOnlyFilter(trace_prefixes))
    root.addHandler(trace_handler)

    root._audio_agent_logging_configured = True  # type: ignore[attr-defined]
    logging.getLogger("audio_agent.api.server").info(
        "logging_configured level=%s backend_log_file=%s llm_log_file=%s trace_log_file=%s",
        level_name,
        str(backend_log_file),
        str(llm_log_file),
        str(trace_log_file),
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

# 兼容旧测试：在 server 模块暴露这些引用
# 注意：这些符号用于 monkeypatch，不改变当前主路由行为
controller = controller
_state = _state
_record_action = _record_action
_rebuild_controller = _rebuild_controller
_err = _err
llm_adapter = llm_adapter
audio_tune = audio_tune

include_all_routers(app)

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
        "--reload",
        action="store_true",
        help="Enable auto-reload (useful during development)",
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug log level")
    return parser.parse_args()


def main():
    args = _parse_cli_args()
    load_dotenv()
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
