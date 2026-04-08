# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tune_orchestrator.py
import importlib
import time
import numpy as np

from audio_agent.api.tune import orchestrator
from audio_agent.domain.agent import (
    run_agent_tuning as run_domain_agent_tuning,
)


# 函数 `_mk_emit_recorder`：自动注释模板，需补充详细说明（Google 风格）。
def _mk_emit_recorder():
    events = []

    def _emit_event_fn(**kwargs):
        events.append(kwargs)

    return events, _emit_event_fn


# 函数 `test_orchestrator_with_design_is_domain_alias`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_with_design_is_domain_alias():
    assert orchestrator.run_agent_tuning_with_design is run_domain_agent_tuning


# 函数 `test_orchestrator_module_alias_resolves_to_tune_package`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_module_alias_resolves_to_tune_package():
    assert importlib.import_module(
        "audio_agent.api.tune.orchestrator"
    ) is importlib.import_module(
        "audio_agent.api.tune",
    )


# 函数 `test_orchestrator_stops_on_fit_good_immediately`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_stops_on_fit_good_immediately():
    audio = np.zeros(800, dtype=np.float64)
    samplerate = 16000

    events, emit_fn = _mk_emit_recorder()

    def apply_profile_fn(x, profile):
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        return {
            "avg_rms_db": -47.0,
            "peak_db": -20.0,
            "dynamic_span_db": 10.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target):
        _ = features, target
        return {"fit": "good", "error_db": 0.0, "message": "ok"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 1.0
        return out

    def llm_step_fn(**kwargs):
        _ = kwargs
        raise AssertionError("fit 已 good，不应调用 llm_step_fn")

    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=5,
        min_step_ms=0,
        use_llm=False,
        request_api_key="",
        request_id="rid-1",
        trace_id="tid-1",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=lambda: {"gain_db": 0.0},
        emit_event_fn=emit_fn,
    )

    assert len(out["history"]) == 1
    assert out["actions"][-1]["action"] in {"stop_fit_good", "stop_early_good_stable"}
    assert out["final_evaluation"]["fit"] == "good"
    assert out["stop_reason"] in {"fit_reached", "early_stop_good_stable"}
    assert any(e.get("event_type") == "upload_tune_started" for e in events)
    assert any(e.get("event_type") == "upload_tune_step" for e in events)
    assert any(e.get("event_type") == "upload_tune_completed" for e in events)


# 函数 `test_orchestrator_max_steps_is_clamped_to_12_and_runs`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_max_steps_is_clamped_to_12_and_runs():
    audio = np.ones(400, dtype=np.float64) * 0.01
    samplerate = 16000

    events, emit_fn = _mk_emit_recorder()

    def apply_profile_fn(x, profile):
        gain = float(profile.get("gain_db", 0.0))
        return np.asarray(x, dtype=np.float64) * (1.0 + gain * 0.0)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        return {
            "avg_rms_db": -60.0,
            "peak_db": -30.0,
            "dynamic_span_db": 12.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target):
        _ = features, target
        return {"fit": "bad", "error_db": 10.0, "message": "still bad"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 0.5
        return out

    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=99,
        min_step_ms=0,
        use_llm=False,
        request_api_key="",
        request_id="rid-2",
        trace_id="tid-2",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=lambda **kwargs: {
            "next_profile": kwargs["profile"],
            "thought": "",
            "llm_used": False,
        },
        default_profile_fn=lambda: {"gain_db": 0.0},
        emit_event_fn=emit_fn,
    )

    assert out["steps"] == 12
    assert len(out["history"]) <= 12


# 函数 `test_orchestrator_respects_min_step_ms`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_respects_min_step_ms():
    audio = np.zeros(320, dtype=np.float64)
    samplerate = 16000

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        return {
            "avg_rms_db": -55.0,
            "peak_db": -25.0,
            "dynamic_span_db": 10.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target):
        _ = features, target
        return {"fit": "bad", "error_db": 6.0, "message": "need tune"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 1.0
        return out

    started = time.perf_counter()
    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=1,
        min_step_ms=120,
        use_llm=False,
        request_api_key="",
        request_id="rid-3",
        trace_id="tid-3",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=lambda **kwargs: {
            "next_profile": kwargs["profile"],
            "thought": "",
            "llm_used": False,
        },
        default_profile_fn=lambda: {"gain_db": 0.0},
        emit_event_fn=lambda **kwargs: None,
    )
    elapsed_ms = (time.perf_counter() - started) * 1000.0

    assert len(out["history"]) == 1
    assert out["history"][0]["step_elapsed_ms"] >= 120.0
    assert elapsed_ms >= 100.0


# 函数 `test_orchestrator_propagates_error_code_from_llm_step`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_propagates_error_code_from_llm_step():
    audio = np.zeros(640, dtype=np.float64)
    samplerate = 16000
    events, emit_fn = _mk_emit_recorder()

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        return {
            "avg_rms_db": -58.0,
            "peak_db": -26.0,
            "dynamic_span_db": 11.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target):
        _ = features, target
        return {"fit": "warn", "error_db": 3.0, "message": "warn"}

    def llm_step_fn(**kwargs):
        profile = dict(kwargs["profile"])
        profile["gain_db"] = float(profile.get("gain_db", 0.0)) + 1.0
        return {
            "next_profile": profile,
            "thought": "fallback numeric",
            "llm_used": False,
            "tool_name": "numeric",
            "tool_args": {},
            "error_code": "llm_parse_failed",
        }

    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=1,
        min_step_ms=0,
        use_llm=True,
        request_api_key="dummy",
        request_id="rid-4",
        trace_id="tid-4",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=lambda p, f, t, history=None: p,
        llm_step_fn=llm_step_fn,
        default_profile_fn=lambda: {"gain_db": 0.0},
        emit_event_fn=emit_fn,
    )

    assert len(out["actions"]) >= 1
    assert out["actions"][0].get("error_code") == "llm_parse_failed"
    step_events = [e for e in events if e.get("event_type") == "upload_tune_step"]
    assert len(step_events) >= 1
    assert step_events[0].get("payload", {}).get("error_code") == "llm_parse_failed"


# 函数 `test_orchestrator_rollback_to_best_when_late_steps_degrade`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_rollback_to_best_when_late_steps_degrade():
    audio = np.zeros(640, dtype=np.float64)
    samplerate = 16000

    state = {"i": 0}
    sequence = [
        {"avg_rms_db": -57.0, "peak_db": -20.0, "dynamic_span_db": 10.0},
        {"avg_rms_db": -50.0, "peak_db": -20.0, "dynamic_span_db": 10.0},
        {"avg_rms_db": -60.0, "peak_db": -20.0, "dynamic_span_db": 10.0},
        {"avg_rms_db": -61.0, "peak_db": -20.0, "dynamic_span_db": 10.0},
        {"avg_rms_db": -62.0, "peak_db": -20.0, "dynamic_span_db": 10.0},
    ]

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        idx = min(state["i"], len(sequence) - 1)
        return dict(sequence[idx])

    def evaluate_step_fn(features, target):
        err = float(target) - float(features["avg_rms_db"])
        return {"fit": "warn", "error_db": err, "message": "iter"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 1.0
        state["i"] += 1
        return out

    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=10,
        min_step_ms=0,
        use_llm=False,
        request_api_key="",
        request_id="rid-5",
        trace_id="tid-5",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=lambda **kwargs: {
            "next_profile": kwargs["profile"],
            "thought": "",
            "llm_used": False,
        },
        default_profile_fn=lambda: {"gain_db": 0.0},
        emit_event_fn=lambda **kwargs: None,
    )

    assert out["best_step"] == 2
    assert out["stop_reason"] in {"early_stop_no_improve", "max_steps_reached"}
    assert any(a.get("action") == "rollback_to_best" for a in out["actions"])


# 函数 `test_orchestrator_first_step_llm_no_change_forces_numeric_fallback`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_first_step_llm_no_change_forces_numeric_fallback():
    audio = np.zeros(512, dtype=np.float64)
    samplerate = 16000

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        return {
            "avg_rms_db": -58.0,
            "peak_db": -20.0,
            "dynamic_span_db": 12.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target):
        _ = target
        err = -47.0 - float(features["avg_rms_db"])
        return {"fit": "warn", "error_db": err, "message": "need tune"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 1.0
        return out

    def llm_step_fn(**kwargs):
        return {
            "next_profile": dict(kwargs["profile"]),
            "thought": "",
            "llm_used": True,
            "tool_name": "adjust_all",
            "tool_args": {},
            "error_code": None,
        }

    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=2,
        min_step_ms=0,
        use_llm=True,
        request_api_key="dummy",
        request_id="rid-6",
        trace_id="tid-6",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=lambda: {
            "gain_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -18.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
        emit_event_fn=lambda **kwargs: None,
    )

    assert len(out["actions"]) >= 1
    assert out["actions"][0]["action"] in {"fallback_numeric_update", "numeric_update"}
    assert any(a.get("action") == "fallback_numeric_update" for a in out["actions"])


# 函数 `test_orchestrator_thought_fallback_when_empty`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_thought_fallback_when_empty():
    audio = np.zeros(256, dtype=np.float64)
    samplerate = 16000

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        return {
            "avg_rms_db": -58.0,
            "peak_db": -20.0,
            "dynamic_span_db": 10.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target):
        _ = target
        return {"fit": "warn", "error_db": 3.0, "message": "warn"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 0.5
        return out

    def llm_step_fn(**kwargs):
        return {
            "next_profile": dict(kwargs["profile"]),
            "thought": "",
            "llm_used": True,
            "tool_name": "adjust_all",
            "tool_args": {},
            "error_code": "llm_parse_failed",
        }

    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=1,
        min_step_ms=0,
        use_llm=True,
        request_api_key="dummy",
        request_id="rid-7",
        trace_id="tid-7",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=lambda: {
            "gain_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -18.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
        emit_event_fn=lambda **kwargs: None,
    )

    assert len(out["history"]) == 1
    thought = out["history"][0].get("thought", "")
    assert isinstance(thought, str) and len(thought.strip()) > 0


# 函数 `test_orchestrator_use_llm_true_without_key_falls_back_numeric`：自动注释模板，需补充详细说明（Google 风格）。
def test_orchestrator_use_llm_true_without_key_falls_back_numeric():
    audio = np.zeros(320, dtype=np.float64)
    samplerate = 16000

    llm_called = {"v": False}

    def apply_profile_fn(x, profile):
        _ = profile
        return np.asarray(x, dtype=np.float64)

    def extract_features_fn(applied, sr):
        _ = applied, sr
        return {
            "avg_rms_db": -59.0,
            "peak_db": -23.0,
            "dynamic_span_db": 9.0,
            "bands": {},
        }

    def evaluate_step_fn(features, target):
        _ = features, target
        return {"fit": "warn", "error_db": 5.0, "message": "warn"}

    def numeric_step_fn(profile, features, target, history=None):
        _ = features, target, history
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 0.8
        return out

    def llm_step_fn(**kwargs):
        llm_called["v"] = True
        return {"next_profile": kwargs["profile"], "thought": "llm", "llm_used": True}

    out = orchestrator.run_agent_tuning(
        audio_data=audio,
        samplerate=samplerate,
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=1,
        min_step_ms=0,
        use_llm=True,
        request_api_key="",
        request_id="rid-8",
        trace_id="tid-8",
        filename="demo.wav",
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=lambda: {"gain_db": 0.0},
        emit_event_fn=lambda **kwargs: None,
    )

    assert llm_called["v"] is False
    assert len(out["history"]) == 1
    assert out["history"][0]["llm_used"] is False
