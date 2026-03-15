import logging
from collections import deque
from typing import Any

from .models import ApplicationComponents, ApplicationSettings


class Application:
    """
    应用层聚合对象：负责组件生命周期管理与基础可观测能力。

    职责边界：
    1) 管理启动/停止状态（start/stop，幂等）；
    2) 协调硬件层的 open_streams/close_streams（若启用自动流管理）；
    3) 提供硬件探测信息汇总（probe_info）；
    4) 提供日志缓冲读取（用于 API / 前端调试面板）。

    该类不负责：
    - 复杂业务策略（交给 decision）；
    - 音频算法细节（交给 analysis）；
    - 硬件细节（交给 hardware backend）。
    """

    def __init__(
        self,
        hardware: Any = None,
        analysis: Any = None,
        decision: Any = None,
        *,
        components: ApplicationComponents | None = None,
        settings: ApplicationSettings | None = None,
    ):
        """
        初始化应用对象。

        参数:
          hardware/analysis/decision:
            兼容旧式直接注入方式。
          components:
            新式组件容器，若提供则优先使用。
          settings:
            应用设置（日志捕获、自动开流等），缺省使用默认值。
        """
        self.settings = settings or ApplicationSettings()

        # 若未传 components，则使用旧参数构造一个组件容器，保持向后兼容
        self.components = components or ApplicationComponents(
            hardware=hardware,
            analysis=analysis,
            decision=decision,
        )
        self.hardware = self.components.hardware
        self.analysis = self.components.analysis
        self.decision = self.components.decision

        # 运行状态：running / stopped
        self._status = "stopped"

        # 硬件探测缓存，避免每次 summary 都触发重探测
        self._probe_cache: dict[str, Any] = {}

        # 日志环形缓冲，最新日志放左侧（appendleft）
        self._log_buffer: deque = deque(maxlen=self.settings.log_buffer_size)
        self._log_handler = None
        self._prev_root_level = None

    @property
    def status(self) -> str:
        """返回当前状态字符串。"""
        return self._status

    @property
    def is_running(self) -> bool:
        """便捷布尔状态：是否处于 running。"""
        return self._status == "running"

    def start(self):
        """
        启动应用（幂等）。

        启动流程：
        1) 若已 running，直接返回 self；
        2) 若开启日志捕获，挂载 root logger handler；
        3) 若开启自动流管理，尝试调用 hardware.open_streams()；
        4) 设置状态为 running，并记录启动日志。
        """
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
        """
        停止应用（幂等）。

        停止流程：
        1) 若本就非 running，仍尝试安全卸载日志 handler 后返回；
        2) 若 running，则尝试调用 hardware.close_streams()；
        3) 状态置为 stopped，写停止日志；
        4) 卸载日志 handler（避免重复挂载或泄露）。
        """
        if not self.is_running:
            self._detach_log_handler()
            return self

        self._call_if_exists(self.hardware, "close_streams")
        self._status = "stopped"
        logging.getLogger(__name__).info("Application stopped")
        self._detach_log_handler()
        return self

    def refresh_probe_info(self) -> dict:
        """
        主动刷新硬件探测信息并缓存。

        行为：
        - hardware 不存在时返回空字典；
        - 尝试调用 hardware.probe_hardware()；
        - 结果缓存到 _probe_cache。

        返回:
          最新 probe 字典副本。
        """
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
        """
        获取探测信息（优先级：decision.hw_info > 本地缓存 > 实时探测）。

        设计原因：
        - 决策引擎中的 hw_info 往往包含能力注入后的完整视图；
        - 若决策层暂无数据，则复用本地缓存；
        - 再不行才触发刷新，避免不必要开销。
        """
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
        """
        返回执行器历史动作列表（浅拷贝）。

        若 decision/executor/history 任一不可用，返回空列表。
        """
        executor = getattr(self.decision, "executor", None)
        history = getattr(executor, "history", None)
        if history is None:
            return []
        return list(history)

    def summary(self) -> dict:
        """
        返回应用摘要信息（供 API / 前端状态面板消费）。

        字段包括：
        - status
        - has_hardware / has_analysis / has_decision
        - probe_info
        """
        return {
            "status": self.status,
            "has_hardware": self.hardware is not None,
            "has_analysis": self.analysis is not None,
            "has_decision": self.decision is not None,
            "probe_info": self.probe_info(),
        }

    def get_logs(self, limit: int = 200):
        """
        读取最近日志（按时间倒序，最新优先）。

        参数:
          limit: 返回条数上限。
        """
        return list(list(self._log_buffer)[:limit])

    def clear_logs(self):
        """清空内存日志缓冲。"""
        self._log_buffer.clear()

    def __enter__(self):
        """上下文协议：进入即 start。"""
        return self.start()

    def __exit__(self, exc_type, exc, tb):
        """上下文协议：退出即 stop，不吞异常。"""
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
        """
        安全调用辅助函数：若对象或方法不存在，返回 default；异常也返回 default。

        用途：
        - 降低跨组件调用耦合；
        - 避免某个可选能力失败导致应用整体不可用。
        """
        if target is None or not hasattr(target, method_name):
            return default

        try:
            method = getattr(target, method_name)
            return method(*args, **kwargs)
        except Exception:
            return default

    def _attach_log_handler(self):
        """
        挂载日志捕获 handler 到 root logger（只挂一次）。

        关键点：
        - 使用内部 Handler 把日志写入 _log_buffer；
        - root level 若高于 INFO，则临时降到 INFO，保证能捕获常见运行日志；
        - 记录旧 level，stop 时恢复。
        """
        if self._log_handler is not None:
            return

        class _BufferHandler(logging.Handler):
            """
            内部日志处理器：将 LogRecord 转成结构化字典写入环形缓冲。
            """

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
        """
        卸载日志 handler 并恢复 root logger 的旧等级。

        该函数可重复调用（幂等），用于 stop 或异常清理路径。
        """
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
