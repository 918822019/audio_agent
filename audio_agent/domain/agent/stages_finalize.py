"""Agent 调参阶段：初始化、早停与收尾。"""

from __future__ import annotations

import time
from typing import Any, Callable

import numpy as np

from .helpers import ensure_thought
from .stages_commit import _stop_iteration
from .types import BestState, CounterState, RuntimeState


def _early_stop_decision(
    *,
    evaluation: dict[str, Any],
    good_small_fluct_count: int,
    no_improve_count: int,
) -> tuple[str, str, str] | None:
    """根据拟合质量与改进趋势给出早停决策。"""

    if evaluation.get("fit") == "good":
        if good_small_fluct_count >= 1:
            return (
                "stop_early_good_stable",
                "early_stop_good_stable",
                "拟合已达标且分数波动很小，提前停止。",
            )
        return (
            "stop_fit_good",
            "fit_reached",
            "当前拟合已达标，停止迭代。",
        )

    if no_improve_count >= 3:
        return (
            "stop_early_no_improve",
            "early_stop_no_improve",
            "连续多轮无明显改进，提前停止并回滚最佳步。",
        )

    return None


def init_runtime(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    initial_profile: dict[str, float] | None,
    default_profile_fn: Callable[[], dict[str, float]],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
) -> RuntimeState:
    """初始化运行态（参数裁剪、初始评估、计数器与事件）。"""

    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    if isinstance(initial_profile, dict) and initial_profile:
        profile = dict(initial_profile)
    else:
        profile = default_profile_fn()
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


def stage_try_early_stop(
    *,
    step: int,
    combined_score: float,
    evaluation: dict[str, Any],
    counters: CounterState,
    actions: list[dict[str, Any]],
    history: list[dict[str, Any]],
    step_started_at: float,
    step_min_ms: int,
    domain_events: list[dict[str, Any]],
) -> str | None:
    """阶段二：尝试早停，若命中则返回停止原因。"""

    early_stop = _early_stop_decision(
        evaluation=evaluation,
        good_small_fluct_count=counters.good_small_fluct_count,
        no_improve_count=counters.no_improve_count,
    )
    if early_stop is None:
        return None

    action_name, reason, step_reasoning = early_stop
    reasoning_text = ensure_thought(
        step_reasoning,
        llm_used=False,
        llm_tool_name="numeric",
    )

    history[-1]["decision_summary"] = (
        f"early_stop action={action_name} reason={reason} fit={evaluation.get('fit')}"
    )

    return _stop_iteration(
        actions=actions,
        history=history,
        step=step,
        action_name=action_name,
        reason=reason,
        combined_score=combined_score,
        thought=reasoning_text,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        event_sink=domain_events,
        evaluation=evaluation,
    )


def finalize_run(runtime: RuntimeState) -> dict[str, Any]:
    """收尾阶段：必要时回滚到最佳步并输出最终结果。"""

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
