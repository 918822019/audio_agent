"""应用层包导出。

汇总并导出 `Application`、工厂、运行时存取函数等应用层的主要符号，
便于上层模块从 `audio_agent.app` 一处导入所需对象。
"""

from .application import Application
from .bootstrap import (
    build_decision_engine,
    create_application,
    load_hardware_capabilities,
    make_default_hardware_backend,
)
from .event_hub import EventHub
from .factory import ApplicationFactory
from .models import ApplicationComponents, ApplicationSettings
from .runtime import RuntimeStore, get_runtime_store

__all__ = [
    "Application",
    "ApplicationComponents",
    "ApplicationFactory",
    "ApplicationSettings",
    "EventHub",
    "RuntimeStore",
    "build_decision_engine",
    "create_application",
    "get_runtime_store",
    "load_hardware_capabilities",
    "make_default_hardware_backend",
]
