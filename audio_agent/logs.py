# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/logs.py
from __future__ import annotations

import inspect
import logging as py_logging
import os
import sys
from pathlib import Path
from typing import Any

from loguru import logger as _raw_loguru_logger


_CONFIGURED_ATTR = "_audio_agent_loguru_configured"
_DEFAULT_LOGGER_NAME = "audio_agent"
_LLM_PREFIXES = (
    "audio_agent.llm.tuning",
    "audio_agent.api.services.tuning_llm",
    "audio_agent.api.services.tuning.llm_adapter",
    "audio_agent.api.tune.llm_adapter",
)
_TRACE_PREFIXES = (
    "audio_agent.api.events",
    "audio_agent.observability",
)
_TRACE_CONTEXT_MODULES = (
    "audio_agent.observability.events",
    "audio_agent.api.events",
)
_LOG_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss,SSS} | {level} | {extra[logger_name]} | "
    "request_id={extra[request_id]} trace_id={extra[trace_id]} | {message}"
)


def _ensure_log_file_ready(file_path: Path) -> None:
    """执行 `_ensure_log_file_ready` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        file_path (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
        if not file_path.exists():
            file_path.touch(exist_ok=True)
    except Exception as exc:
        print(
            f"[audio_agent][logging] failed to prepare log file: {file_path} "
            f"error={exc}",
            file=sys.stderr,
        )


def _current_trace_context() -> tuple[str, str]:
    """执行 `_current_trace_context` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    for module_name in _TRACE_CONTEXT_MODULES:
        events_module = sys.modules.get(module_name)
        if events_module is None:
            continue

        get_trace_context = getattr(events_module, "get_trace_context", None)
        if not callable(get_trace_context):
            continue

        try:
            request_id, trace_id = get_trace_context()
        except Exception:
            continue

        return str(request_id or ""), str(trace_id or "")

    return "", ""


def current_trace_ids() -> tuple[str, str]:
    """执行 `current_trace_ids` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    request_id, trace_id = _current_trace_context()
    return str(request_id or "-") or "-", str(trace_id or "-") or "-"


def _resolved_trace_ids(
    *, request_id: str | None = None, trace_id: str | None = None
) -> tuple[str, str]:
    """执行 `_resolved_trace_ids` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    if request_id is not None or trace_id is not None:
        return str(request_id or "-"), str(trace_id or "-")
    return current_trace_ids()


def _patch_record(record: Any) -> None:
    """执行 `_patch_record` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        record (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    extra = record["extra"]

    logger_name = str(
        extra.get("logger_name") or record.get("name") or _DEFAULT_LOGGER_NAME
    )
    extra["logger_name"] = logger_name

    request_id = str(extra.get("request_id") or "").strip()
    trace_id = str(extra.get("trace_id") or "").strip()
    ctx_request_id, ctx_trace_id = _current_trace_context()

    if not request_id:
        request_id = str(ctx_request_id or "-").strip() or "-"
    if not trace_id:
        trace_id = str(ctx_trace_id or request_id or "-").strip() or "-"

    extra["request_id"] = request_id
    extra["trace_id"] = trace_id


_loguru_logger = _raw_loguru_logger.patch(_patch_record)


def log_debug(
    logger: py_logging.Logger,
    msg: str,
    *args: Any,
    request_id: str | None = None,
    trace_id: str | None = None,
) -> None:
    """执行 `log_debug` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        logger (Any): 参数说明。
        msg (Any): 参数说明。
        *args (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    req_id, trc_id = _resolved_trace_ids(
        request_id=request_id,
        trace_id=trace_id,
    )
    logger.debug(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def log_info(
    logger: py_logging.Logger,
    msg: str,
    *args: Any,
    request_id: str | None = None,
    trace_id: str | None = None,
) -> None:
    """执行 `log_info` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        logger (Any): 参数说明。
        msg (Any): 参数说明。
        *args (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    req_id, trc_id = _resolved_trace_ids(
        request_id=request_id,
        trace_id=trace_id,
    )
    logger.info(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def log_warning(
    logger: py_logging.Logger,
    msg: str,
    *args: Any,
    request_id: str | None = None,
    trace_id: str | None = None,
) -> None:
    """执行 `log_warning` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        logger (Any): 参数说明。
        msg (Any): 参数说明。
        *args (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    req_id, trc_id = _resolved_trace_ids(
        request_id=request_id,
        trace_id=trace_id,
    )
    logger.warning(
        msg,
        *args,
        extra={"request_id": req_id, "trace_id": trc_id},
    )


def log_error(
    logger: py_logging.Logger,
    msg: str,
    *args: Any,
    request_id: str | None = None,
    trace_id: str | None = None,
    fields: dict[str, Any] | None = None,
) -> None:
    """执行 `log_error` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        logger (Any): 参数说明。
        msg (Any): 参数说明。
        *args (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    req_id, trc_id = _resolved_trace_ids(
        request_id=request_id,
        trace_id=trace_id,
    )
    if fields:
        formatted_msg = msg
        if args:
            try:
                formatted_msg = msg % args
            except Exception:
                formatted_msg = f"{msg} args={args}"
        logger.error(
            "%s meta=%s",
            formatted_msg,
            fields,
            extra={"request_id": req_id, "trace_id": trc_id},
        )
        return
    logger.error(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def log_exception(
    logger: py_logging.Logger,
    msg: str,
    *args: Any,
    request_id: str | None = None,
    trace_id: str | None = None,
) -> None:
    """执行 `log_exception` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        logger (Any): 参数说明。
        msg (Any): 参数说明。
        *args (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    req_id, trc_id = _resolved_trace_ids(
        request_id=request_id,
        trace_id=trace_id,
    )
    logger.exception(
        msg,
        *args,
        extra={"request_id": req_id, "trace_id": trc_id},
    )


    return str(record["extra"].get("logger_name") or record.get("name") or "")
    """执行 `_record_logger_name` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        record (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


def _matches_prefixes(record: Any, prefixes: tuple[str, ...]) -> bool:
    """执行 `_matches_prefixes` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        record (Any): 参数说明。
        prefixes (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    logger_name = _record_logger_name(record)
    return any(logger_name.startswith(prefix) for prefix in prefixes)


    return not _matches_prefixes(record, _LLM_PREFIXES + _TRACE_PREFIXES)
    """执行 `_backend_filter` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        record (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


    return _matches_prefixes(record, _LLM_PREFIXES)
    """执行 `_llm_filter` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        record (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


    return _matches_prefixes(record, _TRACE_PREFIXES)
    """执行 `_trace_filter` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        record (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


    def emit(self, record: py_logging.LogRecord) -> None:
    """执行 `_InterceptHandler` 相关逻辑。自动生成注释，请校验并补充。
    """
        """执行 `emit` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            record (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        try:
            level: str | int = _loguru_logger.level(record.levelname).name
        except Exception:
            level = record.levelno

        frame = inspect.currentframe()
        depth = 2
        while frame is not None and frame.f_code.co_filename == py_logging.__file__:
            frame = frame.f_back
            depth += 1

        _loguru_logger.bind(
            logger_name=record.name,
            request_id=getattr(record, "request_id", None),
            trace_id=getattr(record, "trace_id", None),
        ).opt(depth=depth, exception=record.exc_info,).log(level, record.getMessage())


        super().__init__()
    """执行 `LogBufferHandler` 相关逻辑。自动生成注释，请校验并补充。
    """
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            buffer_ref (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.buffer_ref = buffer_ref

    def emit(self, record: py_logging.LogRecord) -> None:
        """执行 `emit` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            record (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        try:
            message = self.format(record)
        except Exception:
            message = record.getMessage()
        self.buffer_ref.appendleft(
            {
                "ts": record.created,
                "level": record.levelname,
                "msg": message,
            }
        )


def _configure_named_stdlib_logger(name: str, level: int) -> None:
    """执行 `_configure_named_stdlib_logger` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
        level (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    logger = py_logging.getLogger(name)
    logger.handlers = [_InterceptHandler()]
    logger.setLevel(level)
    logger.propagate = False


def attach_buffer_handler(
    buffer_ref: Any,
    *,
    min_level: int = py_logging.INFO,
) -> tuple[LogBufferHandler, int]:
    """执行 `attach_buffer_handler` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        buffer_ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    root = py_logging.getLogger()
    previous_root_level = root.level
    if root.level > min_level:
        root.setLevel(min_level)

    handler = LogBufferHandler(buffer_ref)
    formatter = py_logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    handler.setFormatter(formatter)
    root.addHandler(handler)
    return handler, previous_root_level


def detach_buffer_handler(
    handler: LogBufferHandler | None,
    previous_root_level: int | None,
) -> None:
    """执行 `detach_buffer_handler` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        handler (Any): 参数说明。
        previous_root_level (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    if handler is None:
        return

    root = py_logging.getLogger()
    try:
        root.removeHandler(handler)
    except Exception:
        pass

    if previous_root_level is not None:
        try:
            root.setLevel(previous_root_level)
        except Exception:
            pass


def configure_logging(*, force: bool = False, level_name: str | None = None) -> None:
    """执行 `configure_logging` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    resolved_level_name = str(
        level_name or os.environ.get("AUDIO_AGENT_LOG_LEVEL", "INFO")
    ).upper()
    level = getattr(py_logging, resolved_level_name, py_logging.INFO)

    root = py_logging.getLogger()
    if getattr(root, _CONFIGURED_ATTR, False) and not force:
        return

    for handler in list(root.handlers):
        root.removeHandler(handler)

    root.setLevel(level)
    root.addHandler(_InterceptHandler())
    setattr(root, _CONFIGURED_ATTR, True)

    py_logging.captureWarnings(True)

    for logger_name in (
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "fastapi",
    ):
        _configure_named_stdlib_logger(logger_name, level)

    _loguru_logger.remove()

    log_dir = Path(os.environ.get("AUDIO_AGENT_LOG_DIR", "logs")).resolve()
    backup_days = int(os.environ.get("AUDIO_AGENT_LOG_BACKUP_DAYS", "14"))

    backend_log_file = log_dir / os.environ.get(
        "AUDIO_AGENT_BACKEND_LOG_FILE", "backend_app.log"
    )
    llm_log_file = log_dir / os.environ.get("AUDIO_AGENT_LLM_LOG_FILE", "llm_calls.log")
    trace_log_file = log_dir / os.environ.get(
        "AUDIO_AGENT_TRACE_LOG_FILE", "trace_events.log"
    )

    for file_path in (backend_log_file, llm_log_file, trace_log_file):
        _ensure_log_file_ready(file_path)

    _loguru_logger.add(
        sys.stderr,
        level=resolved_level_name,
        format=_LOG_FORMAT,
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )
    _loguru_logger.add(
        str(backend_log_file),
        level=resolved_level_name,
        format=_LOG_FORMAT,
        filter=_backend_filter,
        rotation="00:00",
        retention=backup_days,
        encoding="utf-8",
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )
    _loguru_logger.add(
        str(llm_log_file),
        level=resolved_level_name,
        format=_LOG_FORMAT,
        filter=_llm_filter,
        rotation="00:00",
        retention=backup_days,
        encoding="utf-8",
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )
    _loguru_logger.add(
        str(trace_log_file),
        level=resolved_level_name,
        format=_LOG_FORMAT,
        filter=_trace_filter,
        rotation="00:00",
        retention=backup_days,
        encoding="utf-8",
        enqueue=False,
        backtrace=False,
        diagnose=False,
    )

    py_logging.getLogger("audio_agent.logs").info(
        "logging_configured level=%s backend_log_file=%s llm_log_file=%s "
        "trace_log_file=%s",
        resolved_level_name,
        str(backend_log_file),
        str(llm_log_file),
        str(trace_log_file),
    )


def get_logger(name: str | None = None) -> py_logging.Logger:
    """获取logger。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    configure_logging()
    return py_logging.getLogger(name or _DEFAULT_LOGGER_NAME)


def add_sink(*args: Any, **kwargs: Any) -> int:
    """执行 `add_sink` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        *args (Any): 参数说明。
        **kwargs (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    configure_logging()
    return _loguru_logger.add(*args, **kwargs)


def remove_sink(sink_id: int) -> None:
    """执行 `remove_sink` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        sink_id (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    _loguru_logger.remove(sink_id)


logger = get_logger(_DEFAULT_LOGGER_NAME)


__all__ = [
    "configure_logging",
    "get_logger",
    "current_trace_ids",
    "log_debug",
    "log_info",
    "log_warning",
    "log_error",
    "log_exception",
    "LogBufferHandler",
    "attach_buffer_handler",
    "detach_buffer_handler",
    "add_sink",
    "remove_sink",
    "logger",
]
