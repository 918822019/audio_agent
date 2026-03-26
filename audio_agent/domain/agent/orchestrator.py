from __future__ import annotations

import time
from typing import Any

import numpy as np

from .design import (
    ApplyProfileFn,
    DefaultProfileFn,
    EvaluateStepFn,
    ExtractFeaturesFn,
    LlmStepFn,
    NumericStepFn,
)
from .stage import stages


def _apply_step_state(
    *,
    runtime: Any,
    step_state: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any], float]:
    runtime.applied = step_state["applied"]
    runtime.final_features = step_state["features"]
    runtime.final_evaluation = step_state["evaluation"]
    return (
        step_state["features"],
        step_state["evaluation"],
        float(step_state["combined_score"]),
    )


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

    runtime = stages.init_runtime(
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
        features, evaluation, combined_score = _apply_step_state(
            runtime=runtime,
            step_state=step_state,
        )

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

    return stages.finalize_run(runtime)
