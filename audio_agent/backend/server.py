# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/server.py
import sys
from pathlib import Path

# 兼容“python audio_agent/backend/server.py”直跑方式。
if __package__ is None or __package__ == "":
    _this_file = Path(__file__).resolve()
    _project_root = _this_file.parents[2]
    if str(_project_root) not in sys.path:
        sys.path.insert(0, str(_project_root))

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from audio_agent.backend.routes import audio_tune
from audio_agent.api.services.tuning.compat import service as tuning_service
from audio_agent.llm.tuning import adapter as llm_adapter
from audio_agent.api.state import (
    _err,
    _rebuild_controller,
    _record_action,
    _state,
    controller,
    frontend_directory,
)
from audio_agent.backend.routes import include_all_routers
from audio_agent.backend.routes import include_frontend_router
from audio_agent.logs import configure_logging
from audio_agent.logs import get_logger


    def _fn(*args, **kwargs):
    """执行 `_not_implemented_service` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
        """执行 `_fn` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            *args (Any): 参数说明。
            **kwargs (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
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

logger = get_logger("audio_agent.backend.server")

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
    tuning_service,
    "run_mic_test",
    _not_implemented_service("run_mic_test"),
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
    """执行 `_parse_cli_args` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    import argparse

    parser = argparse.ArgumentParser(
        prog="audio_agent_backend",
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
    """执行 `main` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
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
