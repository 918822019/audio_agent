import importlib

import pytest


@pytest.mark.compat
def test_tuning_auto_judge_alias_resolves_to_judgement_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.auto_judge"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.judgement.auto_judge"
    )


@pytest.mark.compat
def test_tuning_ab_judge_service_alias_resolves_to_judgement_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.ab_judge_service"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.judgement.ab_judge_service"
    )