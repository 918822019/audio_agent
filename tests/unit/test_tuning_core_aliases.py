import importlib

import pytest


@pytest.mark.compat
def test_tuning_service_alias_resolves_to_compat_service_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.service"
    ) is importlib.import_module("audio_agent.api.services.tuning.compat.service")


@pytest.mark.compat
def test_tuning_response_builder_alias_resolves_to_responses_builder():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.response_builder"
    ) is importlib.import_module("audio_agent.api.services.tuning.responses.builder")


@pytest.mark.compat
def test_tuning_result_models_alias_resolves_to_contracts_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.result_models"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.contracts.result_models"
    )


@pytest.mark.compat
def test_tuning_audio_processing_alias_resolves_to_audio_processing_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.audio_processing"
    ) is importlib.import_module("audio_agent.api.services.tuning.audio.processing")


@pytest.mark.compat
def test_tuning_instrumentation_alias_resolves_to_tracing_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.instrumentation"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.tracing.instrumentation"
    )
