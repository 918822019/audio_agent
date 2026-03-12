from __future__ import annotations

from typing import Any, Callable, Optional

from audio_agent.decision import ActionExecutor, DecisionEngine

from .application import Application


def make_default_hardware_backend() -> Any:
    """按可用性顺序构造一个默认硬件后端。"""
    backends = [
        "audio_agent.hardware.backends.sounddevice_backend.SoundDeviceBackend",
        "audio_agent.hardware.backends.coreaudio_backend.CoreAudioBackend",
        "audio_agent.hardware.backends.windows_backend.WindowsBackend",
    ]
    for backend_path in backends:
        try:
            module_path, class_name = backend_path.rsplit(".", 1)
            module = __import__(module_path, fromlist=[class_name])
            backend_class = getattr(module, class_name)
            return backend_class()
        except Exception:
            continue
    return None


def load_hardware_capabilities() -> dict:
    """最佳努力地加载 MCP 硬件能力。"""
    try:
        from audio_agent.mcp.hardware_capabilities import (
            get_hardware_capabilities,
        )

        capabilities = get_hardware_capabilities()
        return capabilities or {}
    except Exception:
        return {}


def build_decision_engine(
    hardware: Any = None,
    action_notifier: Optional[Callable[[dict], None]] = None,
) -> DecisionEngine:
    """集中构造决策引擎及其依赖。"""
    capabilities = load_hardware_capabilities()
    executor = ActionExecutor(notifier=action_notifier)
    return DecisionEngine(
        hw_interface=hardware,
        executor=executor,
        capabilities=capabilities,
    )


def create_application(
    hardware: Any = None,
    analysis: Any = None,
    decision: Any = None,
    action_notifier: Optional[Callable[[dict], None]] = None,
) -> Application:
    """创建带默认依赖的应用实例。"""
    hardware_backend = (
        hardware if hardware is not None else make_default_hardware_backend()
    )
    decision_engine = decision
    if decision_engine is None and hardware_backend is not None:
        decision_engine = build_decision_engine(
            hardware=hardware_backend,
            action_notifier=action_notifier,
        )
    return Application(
        hardware=hardware_backend,
        analysis=analysis,
        decision=decision_engine,
    )
