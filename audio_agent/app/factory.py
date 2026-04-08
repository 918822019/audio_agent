"""应用层依赖工厂：构建默认硬件、策略与决策引擎并组装组件。

该模块提供 `ApplicationFactory`，用于按环境与候选实现装配运行时所需的组件。
工厂实现以“best-effort / non-throwing”为设计原则，便于在受限环境下降级运行。
"""

from __future__ import annotations

import os
from typing import Any, Callable

from audio_agent.judgement import (
    ActionExecutor,
    ContextAwarePolicy,
    DecisionEngine,
    SimplePolicy,
)

from .models import ApplicationComponents, ApplicationSettings


class ApplicationFactory:
    """
    应用层默认依赖工厂（Dependency Factory）。

    该工厂负责把“可选注入 + 默认实现 + 环境变量配置”组合起来，生成最终运行组件。
    核心职责：

    1) 构造默认硬件后端（按候选列表顺序探测）；
    2) 加载硬件能力（MCP capabilities）；
    3) 按环境变量选择决策策略（SimplePolicy / ContextAwarePolicy）；
    4) 构建 DecisionEngine；
    5) 组装 ApplicationComponents（供 Application 使用）。

    这样做的好处：
    - 把“装配复杂度”集中到一个地方；
    - API 层和业务层不必关心底层对象如何初始化；
    - 测试时可通过注入快速替换任意组件。
    """

    def __init__(self, settings: ApplicationSettings | None = None):
        """初始化工厂并加载运行时配置。

        Args:
            settings (ApplicationSettings | None): 可选的应用设置对象；
                未提供时使用 `ApplicationSettings()` 的默认值。
        """
        # 若外部未提供配置，则使用默认配置
        self.settings = settings or ApplicationSettings()

    def make_default_hardware_backend(self) -> Any:
        """
        按配置中的 backend_candidates 顺序实例化硬件后端。

        行为：
        - 依次尝试 import + 实例化；
        - 成功即返回；
        - 全部失败返回 None（不抛异常，保持“可降级启动”）。

        返回:
          后端实例或 None。
        """
        for backend_path in self.settings.backend_candidates:
            backend = self._instantiate_from_path(backend_path)
            if backend is not None:
                return backend
        return None

    def load_hardware_capabilities(self) -> dict:
        """
        读取 MCP 侧硬件能力信息（best-effort）。

        典型返回结构包含：
        - platform
        - backends
          - coreaudio/windows/linux/sounddevice/mock
          - available / set_default_input / set_default_output

        失败策略：
        - 任何异常返回 {}，避免阻断应用启动。
        """
        try:
            from audio_agent.hardware.capabilities import (
                get_hardware_capabilities,
            )

            capabilities = get_hardware_capabilities()
            return capabilities or {}
        except Exception:
            return {}

    def _safe_int_env(self, name: str, default: int, min_value: int = 1) -> int:
        """
        从环境变量读取整数并做安全钳制。

        用途：
        - 解析 DECISION_MAX_ACTIONS 等配置；
        - 防止非法输入导致运行时异常。

        参数:
          name: 环境变量名
          default: 解析失败时默认值
          min_value: 最小允许值

        返回:
          合法整数（>= min_value）
        """
        raw = os.environ.get(name, "").strip()
        if not raw:
            return default
        try:
            val = int(raw)
        except Exception:
            return default
        return max(min_value, val)

    def _safe_float_env(
        self, name: str, default: float, min_value: float = 0.0
    ) -> float:
        """
        从环境变量读取浮点数并做安全钳制。

        用途：
        - 解析 DECISION_DEFAULT_COOLDOWN_SECONDS 等配置。

        参数:
          name: 环境变量名
          default: 解析失败默认值
          min_value: 最小允许值

        返回:
          合法浮点（>= min_value）
        """
        raw = os.environ.get(name, "").strip()
        if not raw:
            return default
        try:
            val = float(raw)
        except Exception:
            return default
        return max(min_value, val)

    def _build_policy(self):
        """
        根据环境变量构建策略对象。

        支持：
        - simple（默认）
        - context_aware / context-aware / contextaware

        关键环境变量：
        - DECISION_POLICY
        - DECISION_MAX_ACTIONS
        - DECISION_DEFAULT_COOLDOWN_SECONDS（仅 context_aware 生效）

        返回:
          BasePolicy 子类实例（SimplePolicy 或 ContextAwarePolicy）
        """
        policy_name = os.environ.get("DECISION_POLICY", "simple").strip().lower()
        max_actions = self._safe_int_env("DECISION_MAX_ACTIONS", default=3, min_value=1)

        if policy_name in {"context_aware", "context-aware", "contextaware"}:
            default_cooldown_seconds = self._safe_float_env(
                "DECISION_DEFAULT_COOLDOWN_SECONDS",
                default=0.0,
                min_value=0.0,
            )
            return ContextAwarePolicy(
                max_actions=max_actions,
                default_cooldown_seconds=default_cooldown_seconds,
            )

        # 兜底与默认：SimplePolicy（保持兼容旧行为）
        return SimplePolicy(max_actions=max_actions)

    def build_decision_engine(
        self,
        hardware: Any = None,
        action_notifier: Callable[[dict], Any] | None = None,
        capabilities: dict | None = None,
    ) -> DecisionEngine:
        """
        构建决策引擎（含执行器、策略、能力注入）。

        参数:
          hardware:
            可选硬件后端，若提供会用于决策引擎硬件探测。
          action_notifier:
            可选事件通知函数（用于动作执行事件广播）。
          capabilities:
            可选能力字典；若不传则自动 load_hardware_capabilities()。

        返回:
          DecisionEngine 实例。
        """
        # 能力优先使用调用方显式传入值，否则工厂自动加载
        resolved_capabilities = capabilities
        if resolved_capabilities is None:
            resolved_capabilities = self.load_hardware_capabilities()

        # 执行器负责重试/熔断/审计等治理能力
        executor = ActionExecutor(notifier=action_notifier)
        # 策略由环境变量驱动（便于灰度）
        policy = self._build_policy()

        return DecisionEngine(
            hw_interface=hardware,
            executor=executor,
            policy=policy,
            capabilities=resolved_capabilities,
        )

    def create_components(
        self,
        hardware: Any = None,
        analysis: Any = None,
        decision: Any = None,
        action_notifier: Callable[[dict], Any] | None = None,
    ) -> ApplicationComponents:
        """
        组装 ApplicationComponents（应用层标准组件容器）。

        组装规则：
        1) hardware 优先用外部注入，否则自动构建默认后端；
        2) capabilities 总是尝试加载（供前端/API/策略消费）；
        3) decision 优先用外部注入，否则在 hardware 可用时自动构建；
        4) analysis 当前直接透传（留给调用方注入）。

        返回:
          ApplicationComponents 数据对象。
        """
        hardware_backend = hardware
        if hardware_backend is None:
            hardware_backend = self.make_default_hardware_backend()

        capabilities = self.load_hardware_capabilities()

        decision_engine = decision
        if decision_engine is None and hardware_backend is not None:
            decision_engine = self.build_decision_engine(
                hardware=hardware_backend,
                action_notifier=action_notifier,
                capabilities=capabilities,
            )

        return ApplicationComponents(
            hardware=hardware_backend,
            analysis=analysis,
            decision=decision_engine,
            capabilities=capabilities,
            action_notifier=action_notifier,
        )

    def _instantiate_from_path(self, dotted_path: str) -> Any:
        """
        通过“模块路径.类名”动态实例化对象。

        示例:
          dotted_path = "audio_agent.hardware.backends.sounddevice_backend.SoundDeviceBackend"

        失败策略：
        - 任意异常返回 None，不向上抛，便于“候选链路继续尝试”。
        """
        try:
            module_path, class_name = dotted_path.rsplit(".", 1)
            module = __import__(module_path, fromlist=[class_name])
            backend_class = getattr(module, class_name)
            return backend_class()
        except Exception:
            return None
