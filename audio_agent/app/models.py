"""应用层的数据模型：配置与组件封装。

包含 `ApplicationSettings` 与 `ApplicationComponents` 等轻量数据结构，
用于在应用装配与运行期间传递配置与组件引用。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

# =========================================================
# 应用层默认后端候选列表
# =========================================================
# 说明：
# - 顺序即优先级：前面的后端优先尝试实例化；
# - 由 ApplicationFactory.make_default_hardware_backend() 按序探测；
# - 若某个后端在当前机器不可用（依赖缺失/平台不支持），会自动回退下一个。
DEFAULT_BACKEND_CANDIDATES = (
    "audio_agent.hardware.backends.sounddevice_backend.SoundDeviceBackend",
    "audio_agent.hardware.backends.coreaudio_backend.CoreAudioBackend",
    "audio_agent.hardware.backends.windows_backend.WindowsBackend",
)


# 类 `ApplicationSettings`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass(slots=True)
class ApplicationSettings:
    """
    应用运行设置（轻量配置模型）。

    为什么单独抽成 dataclass：
    1) 统一管理应用层可调参数，避免散落在各模块中；
    2) 便于测试时注入不同配置（如关闭自动开流/关闭日志捕获）；
    3) 与 ApplicationFactory / Application 解耦，提升可维护性。

    字段说明：
    - auto_open_streams:
        应用 start() 时是否尝试调用 hardware.open_streams()。
        适合“启动即工作”的场景；测试环境通常可设 False。
    - capture_logs:
        是否在 Application 内挂载 root logger handler 并缓存日志。
    - log_buffer_size:
        内存日志环形缓冲大小（超出后自动丢弃最旧日志）。
    - backend_candidates:
        默认后端候选路径列表（字符串 tuple），用于工厂自动探测后端。
    """
    auto_open_streams: bool = True
    capture_logs: bool = True
    log_buffer_size: int = 2000
    backend_candidates: tuple[str, ...] = DEFAULT_BACKEND_CANDIDATES


# 类 `ApplicationComponents`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass(slots=True)
class ApplicationComponents:
    """
    应用组件容器（依赖注入快照）。

    设计目标：
    - 统一携带应用运行所需组件，避免函数参数过长；
    - 让 create_application/factory/application 之间的数据交换更清晰；
    - 作为“装配结果对象”，便于调试与测试断言。

    字段说明：
    - hardware:
        硬件后端实例（如 SoundDeviceBackend / CoreAudioBackend / MockBackend）。
    - analysis:
        分析组件（当前可为空，后续可注入统一分析服务对象）。
    - decision:
        决策引擎实例（通常为 DecisionEngine）。
    - capabilities:
        硬件能力字典（来自 MCP 探测），默认空 dict。
        注意使用 default_factory=dict，避免可变默认参数共享问题。
    - action_notifier:
        动作通知函数（可选），执行器通过它发送事件（如 WS 广播）。
    """
    hardware: Any = None
    analysis: Any = None
    decision: Any = None
    capabilities: dict[str, Any] = field(default_factory=dict)
    action_notifier: Callable[[dict], Any] | None = None
