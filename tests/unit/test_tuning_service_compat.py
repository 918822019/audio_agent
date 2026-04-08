# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tuning_service_compat.py
import importlib

import pytest

from audio_agent.api import services as services_pkg
from audio_agent.api.services import tuning_port
from audio_agent.api.services import tuning_service as legacy_tuning_service
from audio_agent.api.services.tuning import service as tuning_service_impl


# 函数 `test_top_level_tuning_service_exports_canonical_impl`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_top_level_tuning_service_exports_canonical_impl():
    assert (
        importlib.import_module("audio_agent.api.services.tuning_service")
        is tuning_service_impl
    )
    assert legacy_tuning_service.run_audio_tune is tuning_service_impl.run_audio_tune
    assert (
        legacy_tuning_service.make_ab_judge_result
        is tuning_service_impl.make_ab_judge_result
    )


# 函数 `test_tuning_agent_api_alias_resolves_to_tuning_package`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_agent_api_alias_resolves_to_tuning_package():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.agent_api"
    ) is importlib.import_module("audio_agent.api.services.tuning")


# 函数 `test_top_level_tuning_port_alias_resolves_to_services_package`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_top_level_tuning_port_alias_resolves_to_services_package():
    assert (
        importlib.import_module("audio_agent.api.services.tuning_port") is services_pkg
    )


# 函数 `test_tuning_port_defaults_to_canonical_service_module`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_port_defaults_to_canonical_service_module():
    tuning_port.reset_tuning_service()

    assert tuning_port.get_tuning_service() is tuning_service_impl


# 函数 `test_tuning_port_set_and_reset_service`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_port_set_and_reset_service():
    class StubService:
        def run_audio_tune(self, **kwargs):
            return {"ok": True, "kind": "run", **kwargs}

        def make_ab_judge_result(self, **kwargs):
            return {"ok": True, "kind": "ab", **kwargs}

    stub = StubService()

    tuning_port.set_tuning_service(stub)
    assert tuning_port.get_tuning_service() is stub

    tuning_port.reset_tuning_service()
    assert tuning_port.get_tuning_service() is tuning_service_impl


# 函数 `test_module_tuning_service_adapter_forwards_calls`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_module_tuning_service_adapter_forwards_calls():
    class StubModule:
        def run_audio_tune(self, **kwargs):
            return {"ok": True, "kind": "run", **kwargs}

        def make_ab_judge_result(self, **kwargs):
            return {"ok": True, "kind": "ab", **kwargs}

    adapter = tuning_port.ModuleTuningServiceAdapter(StubModule())

    assert adapter.run_audio_tune(step=1) == {
        "ok": True,
        "kind": "run",
        "step": 1,
    }
    assert adapter.make_ab_judge_result(round=2) == {
        "ok": True,
        "kind": "ab",
        "round": 2,
    }
