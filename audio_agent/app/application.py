import logging
from collections import deque
from typing import Any

from .models import ApplicationComponents, ApplicationSettings


class Application:
    """应用层：负责组件装配后的生命周期与观测能力。"""

    def __init__(
        self,
        hardware: Any = None,
        analysis: Any = None,
        decision: Any = None,
        *,
        components: ApplicationComponents | None = None,
        settings: ApplicationSettings | None = None,
    ):
        self.settings = settings or ApplicationSettings()
        self.components = components or ApplicationComponents(
            hardware=hardware,
            analysis=analysis,
            decision=decision,
        )
        self.hardware = self.components.hardware
        self.analysis = self.components.analysis
        self.decision = self.components.decision
        self._status = "stopped"
        self._probe_cache: dict[str, Any] = {}
        self._log_buffer: deque = deque(maxlen=self.settings.log_buffer_size)
        self._log_handler = None
        self._prev_root_level = None

    @property
    def status(self) -> str:
        return self._status

    @property
    def is_running(self) -> bool:
        return self._status == "running"

    def start(self):
        """启动应用层。重复调用时保持幂等。"""
        if self.is_running:
            return self

        if self.settings.capture_logs:
            self._attach_log_handler()

        if self.settings.auto_open_streams:
            self._call_if_exists(self.hardware, "open_streams")

        self._status = "running"
        logging.getLogger(__name__).info("Application started")
        return self

    def stop(self):
        """停止应用层。重复调用时保持幂等。"""
        if not self.is_running:
            self._detach_log_handler()
            return self

        self._call_if_exists(self.hardware, "close_streams")
        self._status = "stopped"
        logging.getLogger(__name__).info("Application stopped")
        self._detach_log_handler()
        return self

    def refresh_probe_info(self) -> dict:
        """刷新硬件探测信息并缓存。"""
        if self.hardware is None:
            self._probe_cache = {}
            return {}

        probe = self._call_if_exists(
            self.hardware,
            "probe_hardware",
            default={},
        )
        self._probe_cache = probe or {}
        return dict(self._probe_cache)

    def probe_info(self) -> dict:
        """优先返回决策引擎缓存，其次返回本地缓存与硬件探测结果。"""
        if self.decision is not None and hasattr(self.decision, "hw_info"):
            try:
                hw_info = self.decision.hw_info or {}
            except Exception:
                hw_info = {}
            if hw_info:
                return hw_info

        if self._probe_cache:
            return dict(self._probe_cache)

        return self.refresh_probe_info()

    def action_history(self) -> list:
        executor = getattr(self.decision, "executor", None)
        history = getattr(executor, "history", None)
        if history is None:
            return []
        return list(history)

    def summary(self) -> dict:
        return {
            "status": self.status,
            "has_hardware": self.hardware is not None,
            "has_analysis": self.analysis is not None,
            "has_decision": self.decision is not None,
            "probe_info": self.probe_info(),
        }

    def get_logs(self, limit: int = 200):
        """返回最近日志条目，按时间降序。"""
        return list(list(self._log_buffer)[:limit])

    def clear_logs(self):
        self._log_buffer.clear()

    def __enter__(self):
        return self.start()

    def __exit__(self, exc_type, exc, tb):
        self.stop()
        return False

    def _call_if_exists(
        self,
        target: Any,
        method_name: str,
        *args: Any,
        default: Any = None,
        **kwargs: Any,
    ) -> Any:
        if target is None or not hasattr(target, method_name):
            return default

        try:
            method = getattr(target, method_name)
            return method(*args, **kwargs)
        except Exception:
            return default

    def _attach_log_handler(self):
        if self._log_handler is not None:
            return

        class _BufferHandler(logging.Handler):
            def __init__(self, buffer_ref):
                super().__init__()
                self.buffer_ref = buffer_ref

            def emit(self, record):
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

        root = logging.getLogger()
        self._prev_root_level = root.level
        if root.level > logging.INFO:
            root.setLevel(logging.INFO)

        handler = _BufferHandler(self._log_buffer)
        formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        handler.setFormatter(formatter)
        root.addHandler(handler)
        self._log_handler = handler

    def _detach_log_handler(self):
        if self._log_handler is None:
            return
        root = logging.getLogger()
        try:
            root.removeHandler(self._log_handler)
        except Exception:
            pass
        if self._prev_root_level is not None:
            try:
                root.setLevel(self._prev_root_level)
            except Exception:
                pass
        self._prev_root_level = None
        self._log_handler = None
