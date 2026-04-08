# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tuning_core_aliases.py
import importlib

import pytest


# 函数 `test_tuning_service_alias_resolves_to_compat_service_module`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_service_alias_resolves_to_compat_service_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.service"
    ) is importlib.import_module("audio_agent.api.services.tuning.compat.service")


# 函数 `test_tuning_response_builder_alias_resolves_to_responses_builder`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_response_builder_alias_resolves_to_responses_builder():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.response_builder"
    ) is importlib.import_module("audio_agent.api.services.tuning.responses.builder")


# 函数 `test_tuning_result_models_alias_resolves_to_contracts_module`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_result_models_alias_resolves_to_contracts_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.result_models"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.contracts.result_models"
    )


# 函数 `test_tuning_audio_processing_alias_resolves_to_audio_processing_module`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_audio_processing_alias_resolves_to_audio_processing_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.audio_processing"
    ) is importlib.import_module("audio_agent.api.services.tuning.audio.processing")


# 函数 `test_tuning_instrumentation_alias_resolves_to_tracing_module`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_instrumentation_alias_resolves_to_tracing_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.instrumentation"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.tracing.instrumentation"
    )
