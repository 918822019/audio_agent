"""运行时存储与控制代理。

提供 `RuntimeStore`：延迟构造应用控制器并保存运行时状态与事件总线；
以及 `ControllerProxy`：对外暴露控制器属性与方法的透明代理，便于在应用重建控制器后引用更新。

模块级的单例 `get_runtime_store()` / `get_controller_proxy()` 供全局使用。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from .bootstrap import create_application
from audio_agent.observability.event_hub import EventHub


CreateApplicationFn = Callable[..., Any]


def _default_mic_profile() -> dict[str, float]:
    """返回默认的麦克风调优配置。

    这些值用于 UI/虚拟后端初始化与默认回退。
    """
    return {
        "gain_db": 0.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "noise_reduction": 0.2,
        "gate_db": -60.0,
    }


def _default_runtime_state() -> dict[str, Any]:
    """返回运行时状态字典的默认初始值。

    state 字段包括 `status`、`backend_mode`、`mic_tuning_profile`、`backend_config` 等。
    """
    return {
        "status": "stopped",
        "backend_mode": "auto",
        "mic_tuning_profile": _default_mic_profile(),
        "backend_config": {
            "virtual": {
                "waveform": "sine",
                "amplitude": 0.1,
                "freq": 1000.0,
                "sweep_end": 8000.0,
            }
        },
        "live_control": {
            "running": False,
            "style_id": "natural_chat",
            "interval": 2.0,
        },
    }


@dataclass(slots=True)
class RuntimeStore:
    """运行时单例存储：负责延迟构造控制器并保存全局运行状态。

    属性:
        controller_factory: 可调用对象，用于创建控制器实例（通常为 `create_application`）。
        event_hub: 事件总线实例，用于进程内事件广播。
        state: 可序列化的运行时状态字典（用于 API / 前端展示）。

    行为:
        - `controller` 属性实现惰性构造：首次访问时调用 `controller_factory`；
        - `rebuild_controller` 用于按新配置重建控制器并更新 `state`。
    """

    controller_factory: CreateApplicationFn = create_application
    event_hub: EventHub = field(default_factory=EventHub)
    state: dict[str, Any] = field(default_factory=_default_runtime_state)
    _controller: Any | None = field(default=None, init=False, repr=False)

    @property
    def controller(self) -> Any:
        """惰性返回当前控制器实例；若未构造则通过 `controller_factory` 构建。"""
        if self._controller is None:
            self._controller = self._build_controller()
        return self._controller

    def rebuild_controller(
        self,
        mode: str,
        virtual_config: dict[str, Any] | None = None,
    ) -> None:
        """根据 `mode` 与可选的虚拟后端配置重建控制器。

        该方法会调用 `controller_factory` 重新创建控制器实例，并将相关信息写入 `state`。
        """
        self._controller = self._build_controller()
        self.state["backend_mode"] = mode
        if virtual_config is not None:
            self.state.setdefault("backend_config", {})
            self.state["backend_config"]["virtual"] = dict(virtual_config)

    def _build_controller(self) -> Any:
        """内部辅助：构造控制器实例（action_notifier 默认为 None）。"""
        return self.controller_factory(action_notifier=None)


class ControllerProxy:
    """对外暴露控制器接口的轻量代理。

    该代理在内部持有 `RuntimeStore` 引用，每次属性访问或方法调用会透传给当前的 `store.controller`，
    因此当应用重建控制器时，代理能自动指向新的实例而不需要在调用方替换引用。
    """

    __slots__ = ("_store",)

    def __init__(self, store: RuntimeStore):
        """创建代理并绑定到给定的 `RuntimeStore` 实例。"""
        self._store = store

    def __getattr__(self, name: str) -> Any:
        """把未命名的属性访问透传给当前的 `store.controller`。"""
        return getattr(self._store.controller, name)

    def __repr__(self) -> str:
        """返回当前控制器实例的字符串表示。"""
        return repr(self._store.controller)


# 模块级单例，供外部通过 `get_runtime_store()` / `get_controller_proxy()` 获取
_runtime_store = RuntimeStore()
_controller_proxy = ControllerProxy(_runtime_store)


def get_runtime_store() -> RuntimeStore:
    """获取模块级的 `RuntimeStore` 单例。"""
    return _runtime_store


def get_controller_proxy() -> ControllerProxy:
    """获取模块级的 `ControllerProxy` 单例。"""
    return _controller_proxy


def frontend_directory() -> Path | None:
    """查找仓库中的 `frontend` 目录并返回其路径（若存在）。

    用于在运行时定位本地前端静态文件以便开发环境使用。
    """
    try:
        current = Path(__file__).resolve()
        for parent in current.parents:
            candidate = parent / "frontend"
            if candidate.exists() and candidate.is_dir():
                return candidate
    except Exception:
        return None
    return None
