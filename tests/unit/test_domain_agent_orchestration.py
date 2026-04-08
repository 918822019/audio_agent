# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_domain_agent_orchestration.py
import numpy as np

from audio_agent.domain.agent.orchestration import run_agent_tuning_loop
from audio_agent.domain.agent.orchestrator import run_agent_tuning_core


# 函数 `test_orchestration_package_exports_canonical_loop`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestration_package_exports_canonical_loop():
    assert run_agent_tuning_loop is run_agent_tuning_core


# 函数 `test_orchestration_loop_stops_immediately_on_good_fit`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestration_loop_stops_immediately_on_good_fit():
    audio = np.zeros(512, dtype=np.float64)

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, samplerate):
        _ = applied, samplerate
        return {
            "avg_rms_db": -47.0,
            "peak_db": -20.0,
            "dynamic_span_db": 10.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target_center):
        _ = features, target_center
        return {"fit": "good", "error_db": 0.0, "message": "ok"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 1.0
        return out

    def llm_step_fn(**kwargs):
        _ = kwargs
        raise AssertionError("fit=good 时不应进入 llm 策略")

    out = run_agent_tuning_loop(
        audio_data=audio,
        samplerate=16000,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=5,
        min_step_ms=0,
        use_llm=False,
        request_api_key="",
        initial_profile=None,
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=lambda: {"gain_db": 0.0},
    )

    assert len(out["history"]) == 1
    assert out["stop_reason"] in {"fit_reached", "early_stop_good_stable"}
    assert out["final_evaluation"]["fit"] == "good"
    assert any(
        e.get("event_type") == "upload_tune_started" for e in out["domain_events"]
    )
    assert any(e.get("event_type") == "upload_tune_step" for e in out["domain_events"])
    assert any(
        e.get("event_type") == "upload_tune_completed" for e in out["domain_events"]
    )


# 函数 `test_orchestration_loop_use_llm_without_key_falls_back_to_numeric`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestration_loop_use_llm_without_key_falls_back_to_numeric():
    audio = np.zeros(320, dtype=np.float64)
    llm_called = {"v": False}

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, samplerate):
        _ = applied, samplerate
        return {
            "avg_rms_db": -59.0,
            "peak_db": -24.0,
            "dynamic_span_db": 9.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target_center):
        _ = features, target_center
        return {"fit": "warn", "error_db": 5.0, "message": "need_tune"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 0.7
        return out

    def llm_step_fn(**kwargs):
        _ = kwargs
        llm_called["v"] = True
        return {"next_profile": kwargs["profile"], "thought": "llm", "llm_used": True}

    out = run_agent_tuning_loop(
        audio_data=audio,
        samplerate=16000,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=1,
        min_step_ms=0,
        use_llm=True,
        request_api_key="",
        initial_profile={"gain_db": 0.0},
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=lambda: {"gain_db": 0.0},
    )

    assert llm_called["v"] is False
    assert len(out["history"]) == 1
    assert out["history"][0]["llm_used"] is False
