from __future__ import annotations

import os
from typing import Any, Callable

from audio_agent.decision import (
    ActionExecutor,
    ContextAwarePolicy,
    DecisionEngine,
    SimplePolicy,
)

from .models import ApplicationComponents, ApplicationSettings


class ApplicationFactory:
    """应用层默认依赖工厂。"""

    def __init__(self, settings: ApplicationSettings | None = None):
        self.settings = settings or ApplicationSettings()

    def make_default_hardware_backend(self) -> Any:
        for backend_path in self.settings.backend_candidates:
            backend = self._instantiate_from_path(backend_path)
            if backend is not None:
                return backend
        return None

    def load_hardware_capabilities(self) -> dict:
        try:
            from audio_agent.mcp.hardware_capabilities import (
                get_hardware_capabilities,
            )

            capabilities = get_hardware_capabilities()
            return capabilities or {}
        except Exception:
            return {}

    def _safe_int_env(self, name: str, default: int, min_value: int = 1) -> int:
        raw = os.environ.get(name, "").strip()
        if not raw:
            return default
        try:
            val = int(raw)
        except Exception:
            return default
        return max(min_value, val)

    def _safe_float_env(self, name: str, default: float, min_value: float = 0.0) -> float:
        raw = os.environ.get(name, "").strip()
        if not raw:
            return default
        try:
            val = float(raw)
        except Exception:
            return default
        return max(min_value, val)

    def _build_policy(self):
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

        # 默认保持兼容
        return SimplePolicy(max_actions=max_actions)

    def build_decision_engine(
        self,
        hardware: Any = None,
        action_notifier: Callable[[dict], Any] | None = None,
        capabilities: dict | None = None,
    ) -> DecisionEngine:
        resolved_capabilities = capabilities
        if resolved_capabilities is None:
            resolved_capabilities = self.load_hardware_capabilities()

        executor = ActionExecutor(notifier=action_notifier)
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
        try:
            module_path, class_name = dotted_path.rsplit(".", 1)
            module = __import__(module_path, fromlist=[class_name])
            backend_class = getattr(module, class_name)
            return backend_class()
        except Exception:
            return None
