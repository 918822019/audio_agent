import logging
from collections import deque


class Application:
    """应用层：负责组合硬件、分析与决策组件的简单协调器。"""

    def __init__(self, hardware=None, analysis=None, decision=None):
        self.hardware = hardware
        self.analysis = analysis
        self.decision = decision
        # 内存日志缓冲（最近的消息，按时间逆序存储）
        self._log_buffer = deque(maxlen=2000)
        self._log_handler = None

    def start(self):
        """启动应用层：打开硬件流并做最小化初始化。"""
        # attach logging handler so internal logs are captured
        self._attach_log_handler()

        # 如果没有传入决策组件且有硬件接口，自动创建并注入 DecisionEngine（最小集成）
        if self.decision is None and self.hardware is not None:
            try:
                from audio_agent.decision.engine import DecisionEngine

                self.decision = DecisionEngine(hw_interface=self.hardware)
                # 尝试在 MCP 启动时将硬件能力信息注入到决策层，便于规则/策略使用
                try:
                    from audio_agent.mcp.hardware_capabilities import (
                        get_hardware_capabilities,
                    )

                    caps = get_hardware_capabilities()
                    # 决策层可通过 .capabilities 或 hw_info 中的 'mcp_capabilities' 读取
                    try:
                        self.decision.capabilities = caps
                    except Exception:
                        pass
                    try:
                        if not isinstance(
                            getattr(self.decision, "hw_info", None), dict
                        ):
                            self.decision.hw_info = {}
                        self.decision.hw_info["mcp_capabilities"] = caps
                    except Exception:
                        pass
                except Exception:
                    # 能力注入非致命：忽略注入错误
                    pass
            except Exception:
                # 失败时保持 None
                self.decision = None

        if self.hardware and hasattr(self.hardware, "open_streams"):
            try:
                self.hardware.open_streams()
            except Exception:
                pass
        logging.getLogger(__name__).info("Application started")

    def stop(self):
        """停止应用层：关闭硬件流并做清理。"""
        if self.hardware and hasattr(self.hardware, "close_streams"):
            try:
                self.hardware.close_streams()
            except Exception:
                pass
        logging.getLogger(__name__).info("Application stopped")
        # detach handler
        self._detach_log_handler()

    def probe_info(self) -> dict:
        """返回当前可用的硬件探测信息。

        优先返回已注入决策引擎缓存的 `hw_info`，否则尝试从 `hardware.probe_hardware()` 获取。
        返回简单的 dict，失败时返回空字典。
        """
        if self.decision is not None and hasattr(self.decision, "hw_info"):
            try:
                return self.decision.hw_info or {}
            except Exception:
                pass

        if self.hardware is not None and hasattr(self.hardware, "probe_hardware"):
            try:
                return self.hardware.probe_hardware() or {}
            except Exception:
                return {}

        return {}

    def _attach_log_handler(self):
        if self._log_handler is not None:
            return

        class _BufHandler(logging.Handler):
            def __init__(self, buf):
                super().__init__()
                self.buf = buf

            def emit(self, record):
                try:
                    msg = self.format(record)
                except Exception:
                    msg = record.getMessage()
                # prepend for easy slicing of recent entries
                self.buf.appendleft(
                    {"ts": record.created, "level": record.levelname, "msg": msg}
                )

        handler = _BufHandler(self._log_buffer)
        fmt = logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
        handler.setFormatter(fmt)
        logging.getLogger().addHandler(handler)
        self._log_handler = handler

    def _detach_log_handler(self):
        if self._log_handler is None:
            return
        try:
            logging.getLogger().removeHandler(self._log_handler)
        except Exception:
            pass
        self._log_handler = None

    def get_logs(self, limit: int = 200):
        """返回最近的日志条目（按时间降序）。"""
        return list(list(self._log_buffer)[:limit])

    def clear_logs(self):
        self._log_buffer.clear()
