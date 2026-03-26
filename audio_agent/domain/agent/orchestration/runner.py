from __future__ import annotations

import time
from typing import Any, Callable

import numpy as np

from ..stage import stages
from .step_context import apply_step_state_to_runtime


def run_agent_tuning_loop(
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
        step_ctx = apply_step_state_to_runtime(
            runtime=runtime,
            step=step,
            step_started_at=step_started_at,
            step_state=step_state,
        )

        maybe_stop = stages.stage_try_early_stop(
            step=step_ctx.step,
            combined_score=step_ctx.combined_score,
            evaluation=step_ctx.evaluation,
            counters=runtime.counters,
            actions=runtime.actions,
            history=runtime.history,
            step_started_at=step_ctx.step_started_at,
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
            features=step_ctx.features,
            evaluation=step_ctx.evaluation,
            history=runtime.history,
            numeric_step_fn=numeric_step_fn,
            llm_step_fn=llm_step_fn,
            user_prompt=user_prompt,
        )

        commit_result = stages.stage_commit_or_stop(
            step=step_ctx.step,
            llm_enabled=runtime.llm_enabled,
            target_center=target_center,
            profile=runtime.profile,
            features=step_ctx.features,
            evaluation=step_ctx.evaluation,
            combined_score=step_ctx.combined_score,
            step_started_at=step_ctx.step_started_at,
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
