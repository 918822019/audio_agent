# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/telemetry.py
from audio_agent.observability import telemetry as _telemetry


TuneEventFacade = _telemetry.TuneEventFacade
event_facade = _telemetry.event_facade
current_trace_ids = _telemetry.current_trace_ids
log_info = _telemetry.log_info
log_warning = _telemetry.log_warning
log_error = _telemetry.log_error
log_exception = _telemetry.log_exception
TraceSession = _telemetry.TraceSession
trace_span = _telemetry.trace_span
event_notify = _telemetry.event_notify


def __getattr__(name: str):
    """执行 `__getattr__` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return getattr(_telemetry, name)


__all__ = list(_telemetry.__all__)
