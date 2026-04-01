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

from audio_agent.logs import configure_logging, get_logger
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
from audio_agent.api.services.tuning.llm import adapter as llm_adapter
from audio_agent.api.services.tuning.compat import service as tuning_service


def _not_implemented_service(name: str):
    def _fn(*args, **kwargs):
        return {
            "ok": False,
            "error": f"{name}_not_implemented",
            "message": (
                f"{name} is not implemented in "
                "audio_agent.api.services.tuning_service"
            ),
        }

    return _fn


load_dotenv()
configure_logging()

app = FastAPI(
    title="Audio Agent API",
    description=(
        "Audio Agent 的统一后端服务，提供硬件探测、决策执行、音频调优（Agent）、"
        "A/B 听感评测、实时控制与 WebSocket 事件推送能力。"
    ),
    version="0.1.0",
)

logger = get_logger("audio_agent.api.server")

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
    tuning_service,
    "run_virtual_test",
    _not_implemented_service("run_virtual_test"),
)
_run_mic_test = getattr(
    tuning_service, "run_mic_test", _not_implemented_service("run_mic_test")
)
_run_wav_mic_test = getattr(
    tuning_service,
    "run_wav_mic_test",
    _not_implemented_service("run_wav_mic_test"),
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
        "/static",
        StaticFiles(directory=str(frontend_dir), html=True),
        name="frontend",
    )
    include_frontend_router(app, frontend_dir)


def _parse_cli_args():
    import argparse

    parser = argparse.ArgumentParser(
        prog="audio_agent_api",
        description=(
            "Run the Audio Agent FastAPI app with uvicorn " "(for local debugging)."
        ),
    )
    parser.add_argument(
        "--host",
        "-H",
        default="127.0.0.1",
        help="Host to bind to",
    )
    parser.add_argument(
        "--port",
        "-p",
        type=int,
        default=8009,
        help="Port to bind to",
    )
    parser.add_argument(
        "--reload",
        action="store_true",
        help="Enable auto-reload (useful during development)",
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="Enable debug log level",
    )
    return parser.parse_args()


def main():
    args = _parse_cli_args()
    load_dotenv()
    if args.debug:
        configure_logging(force=True, level_name="DEBUG")

    log_level = "debug" if args.debug else "info"

    try:
        import uvicorn
    except Exception:
        print(
            (
                "uvicorn is required to run the server. Install with: "
                "pip install 'uvicorn[standard]'"
            ),
            file=sys.stderr,
        )
        sys.exit(1)

    config = uvicorn.Config(
        app=app,
        host=args.host,
        port=args.port,
        log_level=log_level,
        reload=args.reload,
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
