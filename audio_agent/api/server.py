import logging
from logging.handlers import TimedRotatingFileHandler
import os
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from audio_agent.api.routes import include_all_routers, include_frontend_router
from audio_agent.api.state import (
    frontend_directory,
)
from audio_agent.api.services import tuning_service


def _configure_logging() -> None:
    """
    配置全局日志系统（控制台 + 按天滚动文件）。

    设计目标：
    1) 所有模块共享统一日志格式，便于按 request_id/trace_id 检索；
    2) 避免重复注册 handler（开发热重载/测试重复导入常见）；
    3) 控制台用于实时观察，文件用于事后排障与审计。

    环境变量说明：
    - AUDIO_AGENT_LOG_LEVEL:
      日志级别字符串（DEBUG/INFO/WARNING/ERROR），默认 INFO。
    - AUDIO_AGENT_LOG_DIR:
      日志目录，默认 logs。
    - AUDIO_AGENT_LOG_FILE:
      日志文件名，默认 audio_agent.log。
    - AUDIO_AGENT_LOG_BACKUP_DAYS:
      保留天数，默认 14。

    注意：
    - 该函数会给 root logger 挂 Filter，确保缺省记录也有 request_id/trace_id 字段；
    - 日志格式依赖这两个字段，若无 filter 会触发 KeyError。
    """
    # level_name：环境变量原始级别文本（统一转大写以匹配 logging 常量）
    level_name = str(os.environ.get("AUDIO_AGENT_LOG_LEVEL", "INFO")).upper()
    # level：logging 模块实际使用的数字级别
    level = getattr(logging, level_name, logging.INFO)

    # root：根 logger，所有子 logger 默认向其冒泡
    root = logging.getLogger()
    root.setLevel(level)

    # 避免重复添加 handler（如 reload / 测试重复导入）
    if getattr(root, "_audio_agent_logging_configured", False):
        return

    # log_format：统一日志格式，显式包含 request_id/trace_id 方便链路追踪
    log_format = (
        "%(asctime)s | %(levelname)s | %(name)s | "
        "request_id=%(request_id)s trace_id=%(trace_id)s | %(message)s"
    )

    class _TraceContextFilter(logging.Filter):
        """
        日志记录补字段过滤器。

        作用：
        - 某些日志调用未传 extra={"request_id":..., "trace_id":...}；
        - 该 filter 统一兜底为 "-"，避免格式化失败。
        """

        def filter(self, record: logging.LogRecord) -> bool:
            if not hasattr(record, "request_id"):
                record.request_id = "-"
            if not hasattr(record, "trace_id"):
                record.trace_id = "-"
            return True

    formatter = logging.Formatter(log_format)

    # =========================
    # Console Handler
    # =========================
    # stream_handler：输出到 stdout/stderr（依赖 logging 默认流）
    stream_handler = logging.StreamHandler()
    stream_handler.setLevel(level)
    stream_handler.setFormatter(formatter)
    stream_handler.addFilter(_TraceContextFilter())
    root.addHandler(stream_handler)

    # =========================
    # File Handler（按天滚动）
    # =========================
    # log_dir：日志目录绝对路径（resolve 后便于定位）
    log_dir = Path(os.environ.get("AUDIO_AGENT_LOG_DIR", "logs")).resolve()
    log_dir.mkdir(parents=True, exist_ok=True)

    # log_file：最终日志文件路径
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

    # 标记已配置，防止重复执行
    root._audio_agent_logging_configured = True  # type: ignore[attr-defined]

    logging.getLogger("audio_agent.api.server").info(
        "logging_configured level=%s log_file=%s", level_name, str(log_file)
    )


def _not_implemented_service(name: str):
    """
    生成“未实现服务”占位函数。

    参数：
    - name:
      服务名，用于拼接错误信息，例如 run_virtual_test。

    返回：
    - _fn:
      一个可调用函数，返回统一结构的 not_implemented 响应。

    使用场景：
    - 某些测试会 monkeypatch 这些符号；
    - 若真实实现缺失，保留可调用占位避免 import 失败。
    """

    def _fn(*args, **kwargs):
        return {
            "ok": False,
            "error": f"{name}_not_implemented",
            "message": f"{name} is not implemented in audio_agent.api.services.tuning_service",
        }

    return _fn


# 在模块加载时完成日志初始化，保证 app 构建前日志可用
_configure_logging()

# app：全局 FastAPI 应用实例（ASGI 入口）
app = FastAPI(
    title="Audio Agent API",
    description=(
        "Audio Agent 的统一后端服务，提供硬件探测、决策执行、音频调优（Agent）、"
        "A/B 听感评测、实时控制与 WebSocket 事件推送能力。"
    ),
    version="0.1.0",
)

# server 模块 logger（用于启动/异常日志）
logger = logging.getLogger("audio_agent.api.server")

# 统一路由注册（单点，避免重复 include）
include_all_routers(app)

# 向后兼容：为集成测试保留可 monkeypatch 的模块级别名
# 说明：
# - 某些历史测试可能 from server import _run_virtual_test 后直接替换；
# - 因此这里保留这些符号，即便 service 层尚未实现也有兜底。
_run_virtual_test = getattr(
    tuning_service, "run_virtual_test", _not_implemented_service("run_virtual_test")
)
_run_mic_test = getattr(
    tuning_service, "run_mic_test", _not_implemented_service("run_mic_test")
)
_run_wav_mic_test = getattr(
    tuning_service, "run_wav_mic_test", _not_implemented_service("run_wav_mic_test")
)

# CORS 中间件：允许本地前端地址跨域访问 API
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8009", "http://127.0.0.1:8009"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# frontend_dir：自动发现 frontend 目录路径（若存在）
frontend_dir = frontend_directory()
if frontend_dir is not None:
    # /static 挂载静态资源目录（css/js/html）
    app.mount(
        "/static", StaticFiles(directory=str(frontend_dir), html=True), name="frontend"
    )
    # 注册 "/" 首页路由
    include_frontend_router(app, frontend_dir)


def _parse_cli_args():
    """
    解析命令行参数（本地调试入口）。

    支持参数：
    - --host/-H:
      监听地址，默认 127.0.0.1
    - --port/-p:
      监听端口，默认 8009
    - --reload:
      是否启用热重载（开发期常用）
    - --debug:
      是否开启 debug 级别日志
    """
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
    """
    本地启动入口（python -m / 直接运行文件）。

    流程：
    1) 读取 CLI 参数；
    2) 根据 debug 调整根日志级别；
    3) 构建 uvicorn Config/Server；
    4) 启动并处理中断/异常。
    """
    import sys

    args = _parse_cli_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    # uvicorn 使用的日志级别（字符串）
    log_level = "debug" if args.debug else "info"

    try:
        import uvicorn
    except Exception:
        print(
            "uvicorn is required to run the server. Install with: pip install 'uvicorn[standard]'",
            file=sys.stderr,
        )
        sys.exit(1)

    # config：uvicorn 启动配置对象
    config = uvicorn.Config(
        app=app, host=args.host, port=args.port, log_level=log_level, reload=args.reload
    )
    # server：uvicorn 运行实例
    server = uvicorn.Server(config)

    try:
        server.run()
    except KeyboardInterrupt:
        logger.info("KeyboardInterrupt received, shutting down server")
    except Exception:
        logger.exception("Unexpected error while running server")


if __name__ == "__main__":
    main()
