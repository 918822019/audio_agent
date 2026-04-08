# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tuning_judgement_aliases.py
import importlib

import pytest


# 函数 `test_tuning_auto_judge_alias_resolves_to_judgement_module`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_auto_judge_alias_resolves_to_judgement_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.auto_judge"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.judgement.auto_judge"
    )


# 函数 `test_tuning_ab_judge_service_alias_resolves_to_judgement_module`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_tuning_ab_judge_service_alias_resolves_to_judgement_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.ab_judge_service"
    ) is importlib.import_module(
        "audio_agent.api.services.tuning.judgement.ab_judge_service"
    )