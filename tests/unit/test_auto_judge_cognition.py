# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_auto_judge_cognition.py
import pytest

from audio_agent.api.services.tuning.auto_judge import (
    refine_profile_for_next_round_with_cognition,
)


# 函数 `test_refine_with_cognition_detects_muffled_signal`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.unit
@pytest.mark.tune
def test_refine_with_cognition_detects_muffled_signal():
    next_profile, note, cognition = refine_profile_for_next_round_with_cognition(
        current_profile={
            "gain_db": 0.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -20.0,
            "noise_reduction": 0.0,
            "gate_db": -50.0,
        },
        auto_judge={
            "ok": True,
            "winner": "before",
            "reason": "muffled and weak vocal",
            "scores": {"before": 0.61, "after": 0.45},
        },
        prompt_text="想要更贴耳更有磁性",
    )

    assert next_profile is not None
    assert "presence" in note
    assert cognition["strategy"] == "refine"
    assert cognition["status"] == "profile_refined"
    assert "muffled" in cognition["acoustic_signals"]
    assert "close_and_magnetic" in cognition["intent_signals"]
    assert cognition["adjustment_count"] > 0
    assert 0.0 <= cognition["confidence"] <= 1.0


# 函数 `test_refine_with_cognition_holds_when_after_is_better`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.unit
@pytest.mark.tune
def test_refine_with_cognition_holds_when_after_is_better():
    next_profile, note, cognition = refine_profile_for_next_round_with_cognition(
        current_profile={"gain_db": 0.0},
        auto_judge={"ok": True, "winner": "after", "reason": "already better"},
        prompt_text="自然聊天",
    )

    assert next_profile is None
    assert note == "after_already_better"
    assert cognition["strategy"] == "hold"
    assert cognition["status"] == "after_already_better"
    assert cognition["adjustment_count"] == 0
