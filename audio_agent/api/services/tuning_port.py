from __future__ import annotations

from typing import Any, Protocol

from audio_agent.api.services.tuning import service as tuning_service_impl


class TuningServicePort(Protocol):
    def run_audio_tune(self, **kwargs: Any) -> dict[str, Any]: ...

    def make_ab_judge_result(self, **kwargs: Any) -> dict[str, Any]: ...


class ModuleTuningServiceAdapter:
    """将模块函数适配为可替换的服务端口。"""

    def __init__(self, module: Any) -> None:
        self._module = module

    def run_audio_tune(self, **kwargs: Any) -> dict[str, Any]:
        return self._module.run_audio_tune(**kwargs)

    def make_ab_judge_result(self, **kwargs: Any) -> dict[str, Any]:
        return self._module.make_ab_judge_result(**kwargs)


_tuning_service_port: TuningServicePort = ModuleTuningServiceAdapter(
    tuning_service_impl
)


def get_tuning_service() -> TuningServicePort:
    return _tuning_service_port


def set_tuning_service(service: TuningServicePort) -> None:
    global _tuning_service_port
    _tuning_service_port = service


def reset_tuning_service() -> None:
    global _tuning_service_port
    _tuning_service_port = ModuleTuningServiceAdapter(tuning_service_impl)
