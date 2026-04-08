# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_audio_tune_models.py
import importlib

from audio_agent.api.services.tuning import result_models as tuning_result_models
from audio_agent.api.tune.models import (
    ABJudgeServiceResult,
    TuneChainSummary,
    TuneServiceResult,
)


# 函数 `test_tune_models_alias_resolves_to_services_tuning_result_models`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_models_alias_resolves_to_services_tuning_result_models():
    assert (
        importlib.import_module("audio_agent.api.tune.models") is tuning_result_models
    )


# 函数 `test_tune_service_result_from_dict_normalizes_missing_sections`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_service_result_from_dict_normalizes_missing_sections():
    result = TuneServiceResult.from_dict({"ok": True, "history": [1, 2]})

    assert result.ok is True
    assert result.history_count == 2
    assert result.actions_count == 0
    assert result.request == {}
    assert result.auto_judge == {}


# 函数 `test_ab_judge_service_result_from_dict_normalizes_numeric_fields`：自动注释模板，需补充详细说明（Google 风格）。
def test_ab_judge_service_result_from_dict_normalizes_numeric_fields():
    result = ABJudgeServiceResult.from_dict(
        {"ok": True, "winner": "after", "confidence": 0.82, "elapsed_ms": 45}
    )

    assert result.ok is True
    assert result.winner == "after"
    assert result.confidence == 0.82
    assert result.elapsed_ms == 45.0


# 函数 `test_tune_chain_summary_to_payload_omits_none_values`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_chain_summary_to_payload_omits_none_values():
    payload = TuneChainSummary(
        ok=False,
        endpoint="/audio/tune",
        requested_mode="agent",
        resolved_mode="agent",
        service_ok=False,
        total_elapsed_ms=12.5,
        error_code="E_AUDIO_TUNE_FAILED",
    ).to_payload()

    assert payload["ok"] is False
    assert payload["error_code"] == "E_AUDIO_TUNE_FAILED"
    assert "steps" not in payload
