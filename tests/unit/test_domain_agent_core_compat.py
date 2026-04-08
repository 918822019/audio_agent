# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_domain_agent_core_compat.py
import numpy as np

from audio_agent.domain.agent.orchestrator import run_agent_tuning_core


# 函数 `_build_test_fns`：自动注释模板，需补充详细说明（Google 风格）。
def _build_test_fns():
    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, samplerate):
        _ = applied, samplerate
        return {
            "avg_rms_db": -58.0,
            "peak_db": -22.0,
            "dynamic_span_db": 11.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target_center):
        _ = features, target_center
        return {"fit": "warn", "error_db": 3.0, "message": "need_tune"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 0.5
        return out

    def llm_step_fn(**kwargs):
        _ = kwargs
        return {
            "next_profile": dict(kwargs["profile"]),
            "thought": "",
            "llm_used": False,
            "tool_name": "numeric",
            "tool_args": {},
            "error_code": None,
        }

    def default_profile_fn():
        return {"gain_db": 0.0}

    return (
        apply_profile_fn,
        extract_features_fn,
        evaluate_step_fn,
        numeric_step_fn,
        llm_step_fn,
        default_profile_fn,
    )


# 函数 `test_run_agent_tuning_core_contract_is_compatible`：自动注释模板，需补充详细说明（Google 风格）。
def test_run_agent_tuning_core_contract_is_compatible():
    audio = np.zeros(320, dtype=np.float64)
    (
        apply_profile_fn,
        extract_features_fn,
        evaluate_step_fn,
        numeric_step_fn,
        llm_step_fn,
        default_profile_fn,
    ) = _build_test_fns()

    out = run_agent_tuning_core(
        audio_data=audio,
        samplerate=16000,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=1,
        min_step_ms=0,
        use_llm=False,
        request_api_key="",
        initial_profile=None,
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=default_profile_fn,
    )

    expected_keys = {
        "applied_audio",
        "profile",
        "history",
        "actions",
        "final_features",
        "final_evaluation",
        "best_score",
        "best_step",
        "steps",
        "step_min_ms",
        "stop_reason",
        "total_elapsed_ms",
        "agent_debug",
        "domain_events",
    }
    assert expected_keys.issubset(set(out.keys()))
    assert isinstance(out["applied_audio"], np.ndarray)
    assert isinstance(out["history"], list)
    assert isinstance(out["actions"], list)
    assert isinstance(out["domain_events"], list)


# 函数 `test_run_agent_tuning_core_keeps_user_prompt_in_history`：自动注释模板，需补充详细说明（Google 风格）。
def test_run_agent_tuning_core_keeps_user_prompt_in_history():
    audio = np.zeros(320, dtype=np.float64)
    (
        apply_profile_fn,
        extract_features_fn,
        evaluate_step_fn,
        numeric_step_fn,
        llm_step_fn,
        default_profile_fn,
    ) = _build_test_fns()

    out = run_agent_tuning_core(
        audio_data=audio,
        samplerate=16000,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=1,
        min_step_ms=0,
        use_llm=False,
        request_api_key="",
        initial_profile=None,
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=default_profile_fn,
        user_prompt="  人声更清晰一点  ",
    )

    assert len(out["history"]) == 1
    assert out["history"][0]["user_prompt"] == "人声更清晰一点"
