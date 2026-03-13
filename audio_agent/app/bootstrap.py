from __future__ import annotations

from typing import Any, Callable

from .application import Application
from .factory import ApplicationFactory
from .models import ApplicationSettings


def make_default_hardware_backend(
    settings: ApplicationSettings | None = None,
) -> Any:
    """按可用性顺序构造默认硬件后端。"""
    factory = ApplicationFactory(settings=settings)
    return factory.make_default_hardware_backend()


def load_hardware_capabilities(
    settings: ApplicationSettings | None = None,
) -> dict:
    """最佳努力地加载 MCP 硬件能力。"""
    factory = ApplicationFactory(settings=settings)
    return factory.load_hardware_capabilities()


def build_decision_engine(
    hardware: Any = None,
    action_notifier: Callable[[dict], Any] | None = None,
    settings: ApplicationSettings | None = None,
):
    """集中构造决策引擎及其依赖。"""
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
    """创建带默认依赖的应用实例。"""
    factory = ApplicationFactory(settings=settings)
    components = factory.create_components(
        hardware=hardware,
        analysis=analysis,
        decision=decision,
        action_notifier=action_notifier,
    )
    return Application(components=components, settings=factory.settings)
