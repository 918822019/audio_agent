"""Services 高层统一入口（业务侧推荐从这里导入）。"""

import sys
from importlib import import_module
from typing import Any, Protocol, cast

from audio_agent.api.services.tuning import judge_agent_ab
from audio_agent.api.services.tuning import make_ab_judge_result
from audio_agent.api.services.tuning import parse_agent_prompt
from audio_agent.api.services.tuning import run_audio_tune
from audio_agent.api.services.tuning import run_agent_tune
from audio_agent.api.services.tuning.compat import service as tuning_service

# 第一阶段：工具调用 Schema 生成器（便捷重导出）
from audio_agent.api.services.tuning.tools.tool_calling import (
    ToolCallingSchemaGenerator,
    LLMToolIntegration,
)

tool_calling = import_module("audio_agent.api.services.tuning.tools.tool_calling")


class TuningServicePort(Protocol):
    def run_audio_tune(self, **kwargs: Any) -> dict[str, Any]: ...

    def make_ab_judge_result(self, **kwargs: Any) -> dict[str, Any]: ...


class ModuleTuningServiceAdapter:
    """兼容适配器：将 module-like 对象包装为服务端口。"""

    def __init__(self, module: Any) -> None:
        self._module = module

    def run_audio_tune(self, **kwargs: Any) -> dict[str, Any]:
        return self._module.run_audio_tune(**kwargs)

    def make_ab_judge_result(self, **kwargs: Any) -> dict[str, Any]:
        return self._module.make_ab_judge_result(**kwargs)


def _default_tuning_service() -> TuningServicePort:
    from audio_agent.api.services.tuning.compat import (
        service as tuning_service_impl,
    )

    return cast(TuningServicePort, tuning_service_impl)


_tuning_service_port: TuningServicePort | None = None


def get_tuning_service() -> TuningServicePort:
    global _tuning_service_port
    if _tuning_service_port is None:
        _tuning_service_port = _default_tuning_service()
    return _tuning_service_port


def set_tuning_service(service: TuningServicePort) -> None:
    global _tuning_service_port
    _tuning_service_port = service


def reset_tuning_service() -> None:
    global _tuning_service_port
    _tuning_service_port = _default_tuning_service()


sys.modules.setdefault(__name__ + ".tuning_service", tuning_service)
sys.modules.setdefault(__name__ + ".tool_calling", tool_calling)
tuning_port = sys.modules[__name__]
sys.modules.setdefault(__name__ + ".tuning_port", tuning_port)

__all__ = [
    "run_agent_tune",
    "run_audio_tune",
    "parse_agent_prompt",
    "judge_agent_ab",
    "make_ab_judge_result",
    "tuning_service",
    "TuningServicePort",
    "ModuleTuningServiceAdapter",
    "get_tuning_service",
    "set_tuning_service",
    "reset_tuning_service",
    "tuning_port",
    "tool_calling",
    "ToolCallingSchemaGenerator",
    "LLMToolIntegration",
]
