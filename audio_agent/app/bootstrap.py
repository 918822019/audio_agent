"""应用装配辅助函数集合。

本模块暴露若干便捷函数用于构建默认硬件、决策引擎以及一站式创建 `Application` 实例。
这些函数包装了 `ApplicationFactory`，为上层提供开箱即用的入口。
"""

from __future__ import annotations

from typing import Any, Callable

from .application import Application
from .factory import ApplicationFactory
from .models import ApplicationSettings


def make_default_hardware_backend(
    settings: ApplicationSettings | None = None,
) -> Any:
    """
    按可用性顺序构造默认硬件后端。

    设计意图（给调用方的“开箱即用”入口）：
    1) 调用方不需要知道具体后端类（sounddevice/coreaudio/windows 等）；
    2) 后端优先级由 ApplicationSettings.backend_candidates 统一控制；
    3) 由 ApplicationFactory 负责逐个尝试实例化并返回第一个可用实现。

    参数:
      settings:
        可选应用设置对象。若为 None，则工厂内部会使用默认配置。

    返回:
      任意后端实例（类型取决于当前环境可用后端），若全部不可用则可能为 None。
    """
    # 通过工厂对象统一管理“后端选择策略”，避免散落在业务代码里
    factory = ApplicationFactory(settings=settings)
    return factory.make_default_hardware_backend()


def load_hardware_capabilities(
    settings: ApplicationSettings | None = None,
) -> dict:
    """
    最佳努力加载 MCP 硬件能力信息。

    背景：
      MCP（或能力发现模块）会告诉系统：
      - 当前平台有哪些后端可用；
      - 是否支持 set_default_input / set_default_output 等操作。

    设计原则：
      - best-effort：加载失败时不抛出致命异常，而是返回空字典；
      - 让上层（API/决策层）可以基于能力做策略分支，而不是盲目调用。

    参数:
      settings:
        可选配置对象，允许在不同部署场景下切换加载策略。

    返回:
      能力字典（JSON 可序列化结构）。
    """
    factory = ApplicationFactory(settings=settings)
    return factory.load_hardware_capabilities()


def build_decision_engine(
    hardware: Any = None,
    action_notifier: Callable[[dict], Any] | None = None,
    settings: ApplicationSettings | None = None,
):
    """
    集中构造决策引擎及其依赖。

    该函数的价值：
      - 统一“规则+策略+执行器+能力注入”的装配入口；
      - 调用方只需给可选 hardware/notifier，细节由工厂处理；
      - 避免业务代码直接 new 多个底层对象，降低耦合。

    参数:
      hardware:
        可选硬件后端实例。若传入，决策引擎会使用该实例做硬件信息探测；
        若为 None，具体行为由工厂内部决定。
      action_notifier:
        可选通知函数。典型用途是把动作执行事件广播到 WS。
      settings:
        可选应用配置。

    返回:
      已装配好的 DecisionEngine 实例。
    """
    factory = ApplicationFactory(settings=settings)
    return factory.build_decision_engine(
        hardware=hardware,
        action_notifier=action_notifier,
    )


def create_application(
    hardware: Any = None,
    analysis: Any = None,
    decision: Any = None,
    action_notifier: Callable[[dict], Any] | None = None,
    settings: ApplicationSettings | None = None,
) -> Application:
    """
    创建带默认依赖的应用实例（推荐入口）。

    说明：
      这是“应用层的一站式装配函数”，负责：
      1) 调用工厂创建 components（硬件/分析/决策/能力）；
      2) 把 components 与 settings 打包进 Application；
      3) 返回可 start/stop、可观测（日志/summary）的应用对象。

    参数:
      hardware:
        可选注入硬件实现（常用于测试或强制指定后端）。
      analysis:
        可选分析组件（当前可为空，后续可扩展）。
      decision:
        可选决策引擎（若传入，则跳过工厂默认构建）。
      action_notifier:
        可选动作通知函数（如 api_events.notify）。
      settings:
        可选应用配置。

    返回:
      Application 实例（生命周期管理对象）。
    """
    factory = ApplicationFactory(settings=settings)

    # 由工厂统一处理“默认依赖 + 外部注入”的合并逻辑
    components = factory.create_components(
        hardware=hardware,
        analysis=analysis,
        decision=decision,
        action_notifier=action_notifier,
    )

    # 把工厂内部最终生效的 settings 透传给 Application，保证配置一致性
    return Application(components=components, settings=factory.settings)
