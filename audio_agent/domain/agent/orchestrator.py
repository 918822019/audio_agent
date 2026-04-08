# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/domain/agent/orchestrator.py
from __future__ import annotations

from dataclasses import dataclass
import time
from typing import Any, Callable, cast

import numpy as np

from audio_agent.logs import get_logger
from .stage import stages
from .types import BestState, CounterState, RuntimeState


logger = get_logger(__name__)

ApplyProfileFn = Callable[[np.ndarray, dict[str, float]], np.ndarray]
ExtractFeaturesFn = Callable[[np.ndarray, int], dict[str, Any]]
EvaluateStepFn = Callable[[dict[str, Any], float], dict[str, Any]]
NumericStepFn = Callable[..., dict[str, float]]
LlmStepFn = Callable[..., dict[str, Any]]
DefaultProfileFn = Callable[[], dict[str, float]]
EmitEventFn = Callable[..., None]


# 类 `UserIntent`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass(frozen=True)
class UserIntent:
    """用户对目标声音的结构化偏好。"""

    warmth: float | None = None
    clarity: float | None = None
    brightness: float | None = None
    vocal_presence: float | None = None
    dynamic_naturalness: float | None = None
    loudness_preference: float | None = None
    sibilance_tolerance: float | None = None
    notes: str | None = None


# 类 `AgentRunRequest`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass(frozen=True)
class AgentRunRequest:
    """一次调参运行请求的数据载体。"""

    audio_data: np.ndarray
    samplerate: int
    style_id: str
    target_center: float
    max_steps: int
    min_step_ms: int
    use_llm: bool
    request_api_key: str
    request_id: str
    trace_id: str
    filename: str
    initial_profile: dict[str, float] | None = None
    user_intent: UserIntent | None = None


# 类 `AgentRuntimeDesign`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass(frozen=True)
class AgentRuntimeDesign:
    """运行时依赖注入集合（DSP、评估、策略与事件上报）。"""

    apply_profile_fn: ApplyProfileFn
    extract_features_fn: ExtractFeaturesFn
    evaluate_step_fn: EvaluateStepFn
    numeric_step_fn: NumericStepFn
    llm_step_fn: LlmStepFn
    default_profile_fn: DefaultProfileFn
    emit_event_fn: EmitEventFn


def _init_runtime(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    initial_profile: dict[str, float] | None,
    default_profile_fn: DefaultProfileFn,
    extract_features_fn: ExtractFeaturesFn,
    evaluate_step_fn: EvaluateStepFn,
) -> RuntimeState:
    """执行 `_init_runtime` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    profile = (
        dict(initial_profile)
        if isinstance(initial_profile, dict) and initial_profile
        else default_profile_fn()
    )

    history: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    domain_events: list[dict[str, Any]] = []

    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    llm_enabled = bool(use_llm and str(request_api_key or "").strip())

    best = BestState(
        score=float("inf"),
        step=0,
        profile=dict(profile),
        features=None,
        evaluation=None,
        applied=applied.copy(),
    )

    counters = CounterState()

    llm_invalid_error_codes = {
        "llm_invalid_tool_name",
        "llm_invalid_tool_args",
        "llm_parse_failed",
    }

    domain_events.append(
        {
            "event_type": "upload_tune_started",
            "payload": {
                "mode": "agent",
                "max_steps": steps,
                "samplerate": int(samplerate),
                "samples": int(np.asarray(audio_data).size),
            },
        }
    )

    return RuntimeState(
        steps=steps,
        step_min_ms=step_min_ms,
        profile=profile,
        history=history,
        actions=actions,
        domain_events=domain_events,
        applied=applied,
        final_features=final_features,
        final_evaluation=final_evaluation,
        started_at=started_at,
        llm_enabled=llm_enabled,
        best=best,
        counters=counters,
        llm_invalid_error_codes=llm_invalid_error_codes,
        stop_reason="max_steps_reached",
    )


def _finalize_runtime(runtime: RuntimeState) -> dict[str, Any]:
    """执行 `_finalize_runtime` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        runtime (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if runtime.best.step > 0 and runtime.best.step != len(runtime.history):
        runtime.actions.append(
            {
                "step": len(runtime.history),
                "action": "rollback_to_best",
                "reason": "best_checkpoint_selected",
                "best_step": int(runtime.best.step),
                "best_score": (
                    round(float(runtime.best.score), 4)
                    if np.isfinite(runtime.best.score)
                    else None
                ),
            }
        )
        runtime.profile = dict(runtime.best.profile)
        if runtime.best.applied is not None:
            runtime.applied = runtime.best.applied
        if runtime.best.features is not None:
            runtime.final_features = runtime.best.features
        if runtime.best.evaluation is not None:
            runtime.final_evaluation = runtime.best.evaluation

    total_elapsed_ms = (time.perf_counter() - runtime.started_at) * 1000.0
    runtime.domain_events.append(
        {
            "event_type": "upload_tune_completed",
            "payload": {
                "steps": len(runtime.history),
                "fit": (
                    runtime.final_evaluation.get("fit")
                    if runtime.final_evaluation
                    else None
                ),
                "best_score": (
                    round(float(runtime.best.score), 4)
                    if np.isfinite(runtime.best.score)
                    else None
                ),
                "best_step": int(runtime.best.step),
                "stop_reason": runtime.stop_reason,
                "total_elapsed_ms": round(total_elapsed_ms, 2),
                "llm_invalid_count": int(runtime.counters.llm_invalid_count),
                "forced_numeric_count": int(runtime.counters.forced_numeric_count),
            },
        }
    )

    return {
        "applied_audio": runtime.applied,
        "profile": runtime.profile,
        "history": runtime.history,
        "actions": runtime.actions,
        "final_features": runtime.final_features,
        "final_evaluation": runtime.final_evaluation,
        "best_score": (
            float(runtime.best.score) if np.isfinite(runtime.best.score) else None
        ),
        "best_step": int(runtime.best.step),
        "steps": runtime.steps,
        "step_min_ms": runtime.step_min_ms,
        "stop_reason": runtime.stop_reason,
        "total_elapsed_ms": total_elapsed_ms,
        "agent_debug": {
            "llm_invalid_count": int(runtime.counters.llm_invalid_count),
            "forced_numeric_count": int(runtime.counters.forced_numeric_count),
            "llm_cooldown_left": int(max(0, runtime.counters.llm_cooldown_left)),
            "llm_debug": {
                "enabled": bool(runtime.llm_enabled),
                "invalid_error_codes": sorted(list(runtime.llm_invalid_error_codes)),
            },
        },
        "domain_events": runtime.domain_events,
    }


def run_agent_tuning(
    *, request: AgentRunRequest, design: AgentRuntimeDesign
) -> dict[str, Any]:
    """运行agent tuning。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    logger.info(
        (
            "run_agent_tuning(domain entry) start "
            "request_id=%s trace_id=%s filename=%s"
        ),
        request.request_id,
        request.trace_id,
        request.filename,
    )

    out = run_agent_tuning_core(
        audio_data=request.audio_data,
        samplerate=request.samplerate,
        style_id=request.style_id,
        target_center=request.target_center,
        max_steps=request.max_steps,
        min_step_ms=request.min_step_ms,
        use_llm=request.use_llm,
        request_api_key=request.request_api_key,
        initial_profile=request.initial_profile,
        apply_profile_fn=design.apply_profile_fn,
        extract_features_fn=design.extract_features_fn,
        evaluate_step_fn=design.evaluate_step_fn,
        numeric_step_fn=design.numeric_step_fn,
        llm_step_fn=design.llm_step_fn,
        default_profile_fn=design.default_profile_fn,
    )

    for raw_event in out.get("domain_events", []):
        if not isinstance(raw_event, dict):
            continue
        evt = cast(dict[str, Any], raw_event)
        event_type = evt.get("event_type")
        payload = evt.get("payload")
        if not isinstance(event_type, str):
            continue
        design.emit_event_fn(
            event_type=event_type,
            request_id=request.request_id,
            trace_id=request.trace_id,
            payload=payload if isinstance(payload, dict) else {},
        )

    out.pop("domain_events", None)
    return out


# 函数 `run_agent_tuning_core`：自动注释模板，需补充详细说明（Google 风格）。
def run_agent_tuning_core(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    initial_profile: dict[str, float] | None,
    apply_profile_fn: ApplyProfileFn,
    extract_features_fn: ExtractFeaturesFn,
    evaluate_step_fn: EvaluateStepFn,
    numeric_step_fn: NumericStepFn,
    llm_step_fn: LlmStepFn,
    default_profile_fn: DefaultProfileFn,
    user_prompt: str | None = None,
) -> dict[str, Any]:
    """执行音频 Agent 调参主循环。"""

    runtime = _init_runtime(
        audio_data=audio_data,
        samplerate=samplerate,
        target_center=target_center,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        use_llm=use_llm,
        request_api_key=request_api_key,
        initial_profile=initial_profile,
        default_profile_fn=default_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
    )

    for step in range(1, runtime.steps + 1):
        step_started_at = time.perf_counter()

        step_state = stages.stage_evaluate_and_track(
            step=step,
            audio_data=audio_data,
            samplerate=samplerate,
            target_center=target_center,
            profile=runtime.profile,
            history=runtime.history,
            best=runtime.best,
            counters=runtime.counters,
            apply_profile_fn=apply_profile_fn,
            extract_features_fn=extract_features_fn,
            evaluate_step_fn=evaluate_step_fn,
            user_prompt=user_prompt,
        )
        runtime.applied = step_state["applied"]
        runtime.final_features = step_state["features"]
        runtime.final_evaluation = step_state["evaluation"]
        features = step_state["features"]
        evaluation = step_state["evaluation"]
        combined_score = float(step_state["combined_score"])

        maybe_stop = stages.stage_try_early_stop(
            step=step,
            combined_score=combined_score,
            evaluation=evaluation,
            counters=runtime.counters,
            actions=runtime.actions,
            history=runtime.history,
            step_started_at=step_started_at,
            step_min_ms=runtime.step_min_ms,
            domain_events=runtime.domain_events,
        )
        if maybe_stop is not None:
            runtime.stop_reason = maybe_stop
            break

        decision_candidate = stages.stage_select_strategy_and_candidate(
            style_id=style_id,
            target_center=target_center,
            request_api_key=request_api_key,
            llm_enabled=runtime.llm_enabled,
            llm_invalid_error_codes=runtime.llm_invalid_error_codes,
            counters=runtime.counters,
            profile=runtime.profile,
            features=features,
            evaluation=evaluation,
            history=runtime.history,
            numeric_step_fn=numeric_step_fn,
            llm_step_fn=llm_step_fn,
            user_prompt=user_prompt,
        )

        commit_result = stages.stage_commit_or_stop(
            step=step,
            llm_enabled=runtime.llm_enabled,
            target_center=target_center,
            profile=runtime.profile,
            features=features,
            evaluation=evaluation,
            combined_score=combined_score,
            step_started_at=step_started_at,
            step_min_ms=runtime.step_min_ms,
            history=runtime.history,
            actions=runtime.actions,
            domain_events=runtime.domain_events,
            counters=runtime.counters,
            numeric_step_fn=numeric_step_fn,
            decision_candidate=decision_candidate,
        )
        runtime.profile = commit_result["profile"]
        if commit_result["stopped"]:
            runtime.stop_reason = commit_result["stop_reason"]
            break

    return _finalize_runtime(runtime)
