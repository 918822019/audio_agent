"""Agent 调参阶段：评估与追踪。"""

from __future__ import annotations

from typing import Any, Callable

import numpy as np

from ..helpers import compute_combined_score, relative_improve
from ..types import BestState, CounterState


def _evaluate_current_step(
    *,
    audio_data: np.ndarray,
    profile: dict[str, float],
    samplerate: int,
    target_center: float,
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
) -> tuple[np.ndarray, dict[str, Any], dict[str, Any], float]:
    """执行当前 profile：应用处理、提特征、评估并计算综合分。"""

    applied = apply_profile_fn(audio_data, profile)
    features = extract_features_fn(applied, samplerate)
    evaluation = evaluate_step_fn(features, target_center)
    combined_score = compute_combined_score(
        features=features,
        evaluation=evaluation,
        target_center=target_center,
    )
    return applied, features, evaluation, combined_score


def _update_best_and_counters(
    *,
    step: int,
    profile: dict[str, float],
    applied: np.ndarray,
    features: dict[str, Any],
    evaluation: dict[str, Any],
    combined_score: float,
    best: BestState,
    counters: CounterState,
) -> None:
    """更新最优解快照与相关计数器状态。"""

    prev_best = best.score
    improved = combined_score < best.score
    improve_ratio = relative_improve(prev_best, combined_score)

    if improved:
        best.score = combined_score
        best.step = step
        best.profile = dict(profile)
        best.features = features
        best.evaluation = evaluation
        best.applied = applied.copy()
        counters.no_improve_count = 0
    else:
        counters.no_improve_count += 1

    if evaluation.get("fit") == "good":
        if abs(improve_ratio) < 0.01:
            counters.good_small_fluct_count += 1
        else:
            counters.good_small_fluct_count = 0
    else:
        counters.good_small_fluct_count = 0


def _append_history(
    *,
    history: list[dict[str, Any]],
    step: int,
    profile: dict[str, float],
    features: dict[str, Any],
    evaluation: dict[str, Any],
    combined_score: float,
    best_score: float,
    best_step: int,
    user_prompt: str | None = None,
) -> None:
    """向历史记录追加当前 step 的结构化快照。"""

    history.append(
        {
            "step": step,
            "profile": dict(profile),
            "features": features,
            "evaluation": evaluation,
            "combined_score": round(float(combined_score), 4),
            "thought": "",
            "llm_used": False,
            "step_elapsed_ms": 0.0,
            "best_score_so_far": round(float(best_score), 4),
            "best_step_so_far": int(best_step),
            "user_prompt": (str(user_prompt).strip() if user_prompt else ""),
            "decision_summary": "",
        }
    )


def stage_evaluate_and_track(
    *,
    step: int,
    audio_data: np.ndarray,
    samplerate: int,
    target_center: float,
    profile: dict[str, float],
    history: list[dict[str, Any]],
    best: BestState,
    counters: CounterState,
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    user_prompt: str | None = None,
) -> dict[str, Any]:
    """阶段一：评估当前配置并写入 best/counter/history。"""

    applied, features, evaluation, combined_score = _evaluate_current_step(
        audio_data=audio_data,
        profile=profile,
        samplerate=samplerate,
        target_center=target_center,
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
    )

    _update_best_and_counters(
        step=step,
        profile=profile,
        applied=applied,
        features=features,
        evaluation=evaluation,
        combined_score=combined_score,
        best=best,
        counters=counters,
    )

    _append_history(
        history=history,
        step=step,
        profile=profile,
        features=features,
        evaluation=evaluation,
        combined_score=combined_score,
        best_score=best.score,
        best_step=best.step,
        user_prompt=user_prompt,
    )

    return {
        "applied": applied,
        "features": features,
        "evaluation": evaluation,
        "combined_score": combined_score,
    }
