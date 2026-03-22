from __future__ import annotations

import time
from typing import Any, Callable

import numpy as np

from .stages import (
    finalize_run,
    init_runtime,
    stage_apply_decision,
    stage_decide_next_profile,
    stage_evaluate_and_track,
    stage_try_early_stop,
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
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
) -> dict[str, Any]:
    runtime = init_runtime(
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

        step_state = stage_evaluate_and_track(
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
        )
        runtime.applied = step_state["applied"]
        features = step_state["features"]
        evaluation = step_state["evaluation"]
        combined_score = step_state["combined_score"]
        runtime.final_features = features
        runtime.final_evaluation = evaluation

        maybe_stop = stage_try_early_stop(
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

        selection = stage_decide_next_profile(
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
        )

        applied_decision = stage_apply_decision(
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
            selection=selection,
        )
        runtime.profile = applied_decision["profile"]
        if applied_decision["stopped"]:
            runtime.stop_reason = applied_decision["stop_reason"]
            break

    return finalize_run(runtime)
