"""Agent stages 分层门面导出（精简版）。

将原先分散在多个 stage 文件中的逻辑集中到本文件，减少文件数量与跨文件跳转成本。
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np

from ..helpers import (
    call_numeric_step_compat,
    compute_combined_score,
    compute_step_elapsed_ms,
    ensure_thought,
    profile_changed_significantly,
    relative_improve,
)
from ..types import BestState, CounterState, RuntimeState


# =========================
# 运行态初始化 / 收尾
# =========================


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


# =========================
# 评估与追踪
# =========================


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


# =========================
# 事件与停止
# =========================


def collect_upload_tune_step_event(
    *,
    event_sink: list[dict[str, Any]],
    step: int,
    action: str,
    fit: Any,
    error_db: Any,
    combined_score: float,
    thought: str,
    step_elapsed_ms: float,
    llm_used: bool | None = None,
    error_code: Any = None,
    include_llm_used: bool = False,
    include_error_code: bool = False,
) -> None:
    payload: dict[str, Any] = {
        "step": step,
        "action": action,
        "fit": fit,
        "error_db": error_db,
        "combined_score": round(float(combined_score), 4),
        "thought": thought,
        "step_elapsed_ms": round(float(step_elapsed_ms), 2),
    }
    if include_llm_used:
        payload["llm_used"] = bool(llm_used)
    if include_error_code:
        payload["error_code"] = error_code
    event_sink.append({"event_type": "upload_tune_step", "payload": payload})


def finalize_step_and_collect_event(
    *,
    history: list[dict[str, Any]],
    step_started_at: float,
    step_min_ms: int,
    thought: str,
    event_sink: list[dict[str, Any]],
    step: int,
    action: str,
    evaluation: dict[str, Any],
    combined_score: float,
    llm_used: bool | None = None,
    error_code: Any = None,
    include_llm_used: bool = False,
    include_error_code: bool = False,
) -> float:
    step_elapsed_ms = compute_step_elapsed_ms(step_started_at, step_min_ms)
    history[-1]["step_elapsed_ms"] = step_elapsed_ms
    history[-1]["thought"] = thought
    if llm_used is not None:
        history[-1]["llm_used"] = bool(llm_used)

    collect_upload_tune_step_event(
        event_sink=event_sink,
        step=step,
        action=action,
        fit=evaluation.get("fit"),
        error_db=evaluation.get("error_db"),
        combined_score=combined_score,
        thought=thought,
        step_elapsed_ms=step_elapsed_ms,
        llm_used=llm_used,
        error_code=error_code,
        include_llm_used=include_llm_used,
        include_error_code=include_error_code,
    )
    return step_elapsed_ms


def stop_iteration(
    *,
    actions: list[dict[str, Any]],
    history: list[dict[str, Any]],
    step: int,
    action_name: str,
    reason: str,
    combined_score: float,
    thought: str,
    step_started_at: float,
    step_min_ms: int,
    event_sink: list[dict[str, Any]],
    evaluation: dict[str, Any],
    llm_used: bool | None = None,
    error_code: Any = None,
    include_error_code: bool = False,
    extra_action_fields: dict[str, Any] | None = None,
) -> str:
    action_item: dict[str, Any] = {
        "step": step,
        "action": action_name,
        "reason": reason,
        "combined_score": round(float(combined_score), 4),
    }
    if extra_action_fields:
        action_item.update(extra_action_fields)
    actions.append(action_item)

    finalize_step_and_collect_event(
        history=history,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        thought=thought,
        event_sink=event_sink,
        step=step,
        action=action_name,
        evaluation=evaluation,
        combined_score=combined_score,
        llm_used=llm_used,
        error_code=error_code,
        include_error_code=include_error_code,
    )
    return reason


# =========================
# 早停
# =========================


def _early_stop_decision(
    *,
    evaluation: dict[str, Any],
    good_small_fluct_count: int,
    no_improve_count: int,
) -> tuple[str, str, str] | None:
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

    history[-1][
        "decision_summary"
    ] = f"early_stop action={action_name} reason={reason} fit={evaluation.get('fit')}"

    return stop_iteration(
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


# =========================
# 策略选择
# =========================


def _numeric_candidate(
    *,
    profile: dict[str, float],
    features: dict[str, Any],
    target_center: float,
    history: list[dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    evaluation: dict[str, Any],
    llm_enabled: bool,
    llm_cooldown_left: int,
) -> dict[str, Any]:
    next_profile = call_numeric_step_compat(
        numeric_step_fn,
        profile,
        features,
        target_center,
        history,
    )
    if llm_enabled and llm_cooldown_left > 0:
        step_reasoning = f"LLM 冷却中，数值公式调参：error_db={evaluation.get('error_db')}"
        cooldown_consumed = True
        source = "fallback"
    else:
        step_reasoning = f"数值公式调参：error_db={evaluation.get('error_db')}"
        cooldown_consumed = False
        source = "numeric"

    return {
        "next_profile": next_profile,
        "step_reasoning": ensure_thought(
            step_reasoning,
            llm_used=False,
            llm_tool_name="numeric",
        ),
        "step_llm_used": False,
        "llm_tool_name": "numeric",
        "llm_tool_args": {},
        "llm_error_code": None,
        "used_exception_fallback": False,
        "cooldown_consumed": cooldown_consumed,
        "decision_source": source,
    }


def _select_next_profile(
    *,
    llm_enabled: bool,
    llm_cooldown_left: int,
    profile: dict[str, float],
    features: dict[str, Any],
    target_center: float,
    style_id: str,
    history: list[dict[str, Any]],
    request_api_key: str,
    evaluation: dict[str, Any],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    user_prompt: str | None = None,
) -> dict[str, Any]:
    if llm_enabled and llm_cooldown_left <= 0:
        try:
            llm_result = llm_step_fn(
                profile=profile,
                features=features,
                target_center_db=target_center,
                style_id=style_id,
                history=history,
                api_key_override=request_api_key,
                prompt_text=user_prompt,
            )
            return {
                "next_profile": llm_result["next_profile"],
                "step_reasoning": ensure_thought(
                    llm_result.get("thought", ""),
                    llm_used=bool(llm_result.get("llm_used", False)),
                    llm_tool_name=llm_result.get("tool_name", "adjust_all"),
                ),
                "step_llm_used": bool(llm_result.get("llm_used", False)),
                "llm_tool_name": llm_result.get("tool_name", "adjust_all"),
                "llm_tool_args": llm_result.get("tool_args", {}),
                "llm_error_code": llm_result.get("error_code"),
                "used_exception_fallback": False,
                "cooldown_consumed": False,
                "decision_source": "llm",
            }
        except Exception:
            return {
                "next_profile": call_numeric_step_compat(
                    numeric_step_fn,
                    profile,
                    features,
                    target_center,
                    history,
                ),
                "step_reasoning": ensure_thought(
                    f"LLM 调用异常，已回退数值公式调参：error_db={evaluation.get('error_db')}",
                    llm_used=False,
                    llm_tool_name="numeric_fallback_on_exception",
                ),
                "step_llm_used": False,
                "llm_tool_name": "numeric_fallback_on_exception",
                "llm_tool_args": {},
                "llm_error_code": "llm_step_exception",
                "used_exception_fallback": True,
                "cooldown_consumed": False,
                "decision_source": "fallback",
            }

    return _numeric_candidate(
        profile=profile,
        features=features,
        target_center=target_center,
        history=history,
        numeric_step_fn=numeric_step_fn,
        evaluation=evaluation,
        llm_enabled=llm_enabled,
        llm_cooldown_left=llm_cooldown_left,
    )


def _update_strategy_counters(
    *,
    counters: CounterState,
    decision_candidate: dict[str, object],
    llm_invalid_error_codes: set[str],
) -> None:
    if decision_candidate.get("used_exception_fallback"):
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2

    if decision_candidate.get("cooldown_consumed"):
        counters.llm_cooldown_left -= 1

    llm_error_code = decision_candidate.get("llm_error_code")
    if llm_error_code in llm_invalid_error_codes:
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2
    elif decision_candidate.get("step_llm_used"):
        counters.llm_invalid_count = 0


def _apply_strategy_history_debug(
    *,
    history: list[dict[str, object]],
    decision_candidate: dict[str, object],
) -> None:
    step_reasoning = ensure_thought(
        decision_candidate.get("step_reasoning", ""),
        llm_used=bool(decision_candidate.get("step_llm_used", False)),
        llm_tool_name=str(decision_candidate.get("llm_tool_name", "numeric")),
    )
    decision_candidate["step_reasoning"] = step_reasoning

    history[-1]["thought"] = step_reasoning
    history[-1]["llm_used"] = bool(decision_candidate.get("step_llm_used", False))
    history[-1]["decision_summary"] = (
        f"source={decision_candidate.get('decision_source')} "
        f"tool={decision_candidate.get('llm_tool_name')} "
        f"llm_used={decision_candidate.get('step_llm_used')} "
        f"error_code={decision_candidate.get('llm_error_code')}"
    )


def stage_select_strategy_and_candidate(
    *,
    style_id: str,
    target_center: float,
    request_api_key: str,
    llm_enabled: bool,
    llm_invalid_error_codes: set[str],
    counters: CounterState,
    profile: dict[str, float],
    features: dict[str, Any],
    evaluation: dict[str, Any],
    history: list[dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    user_prompt: str | None = None,
) -> dict[str, Any]:
    decision_candidate = _select_next_profile(
        llm_enabled=llm_enabled,
        llm_cooldown_left=counters.llm_cooldown_left,
        profile=profile,
        features=features,
        target_center=target_center,
        style_id=style_id,
        history=history,
        request_api_key=request_api_key,
        evaluation=evaluation,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        user_prompt=user_prompt,
    )

    _update_strategy_counters(
        counters=counters,
        decision_candidate=decision_candidate,
        llm_invalid_error_codes=llm_invalid_error_codes,
    )
    _apply_strategy_history_debug(
        history=history,
        decision_candidate=decision_candidate,
    )
    return decision_candidate


# =========================
# 提交 / 停止
# =========================


@dataclass(frozen=True)
class CommitContext:
    step: int
    llm_enabled: bool
    target_center: float
    profile: dict[str, float]
    features: dict[str, Any]
    evaluation: dict[str, Any]
    combined_score: float
    step_started_at: float
    step_min_ms: int
    history: list[dict[str, Any]]
    actions: list[dict[str, Any]]
    domain_events: list[dict[str, Any]]
    counters: CounterState
    numeric_step_fn: Callable[..., dict[str, float]]


def _stop_on_llm_finish(ctx: CommitContext, decision_candidate: dict[str, Any]) -> dict[str, Any]:
    step_reasoning = decision_candidate["step_reasoning"]
    step_llm_used = decision_candidate["step_llm_used"]
    llm_tool_name = decision_candidate["llm_tool_name"]
    llm_tool_args = decision_candidate["llm_tool_args"]
    llm_error_code = decision_candidate["llm_error_code"]

    if not (ctx.llm_enabled and llm_tool_name == "finish"):
        return {"matched": False}

    stop_reason = stop_iteration(
        actions=ctx.actions,
        history=ctx.history,
        step=ctx.step,
        action_name="stop_llm_finish",
        reason="llm_finish",
        combined_score=ctx.combined_score,
        thought=step_reasoning,
        step_started_at=ctx.step_started_at,
        step_min_ms=ctx.step_min_ms,
        event_sink=ctx.domain_events,
        evaluation=ctx.evaluation,
        llm_used=step_llm_used,
        error_code=llm_error_code,
        include_error_code=True,
        extra_action_fields={
            "tool": llm_tool_name,
            "reason": str(llm_tool_args.get("reason", "LLM 主动判断达标")),
            "thought": step_reasoning,
            "llm_used": step_llm_used,
            "error_code": llm_error_code,
            "decision_source": "llm",
        },
    )
    return {
        "matched": True,
        "profile": ctx.profile,
        "stop_reason": stop_reason,
        "stopped": True,
    }


def _stop_or_force_on_no_change(ctx: CommitContext, decision_candidate: dict[str, Any]) -> dict[str, Any] | None:
    step_reasoning = decision_candidate["step_reasoning"]
    step_llm_used = decision_candidate["step_llm_used"]
    llm_error_code = decision_candidate["llm_error_code"]
    next_profile = decision_candidate["next_profile"]
    decision_source = decision_candidate.get("decision_source", "numeric")

    if profile_changed_significantly(ctx.profile, next_profile):
        return None

    if ctx.step == 1:
        forced_numeric = call_numeric_step_compat(
            ctx.numeric_step_fn,
            ctx.profile,
            ctx.features,
            ctx.target_center,
            ctx.history,
        )
        if profile_changed_significantly(ctx.profile, forced_numeric):
            ctx.counters.forced_numeric_count += 1
            ctx.actions.append(
                {
                    "step": ctx.step,
                    "action": "fallback_numeric_update",
                    "reason": "llm_no_change_at_first_step",
                    "from": dict(ctx.profile),
                    "to": dict(forced_numeric),
                    "error_db": ctx.evaluation.get("error_db"),
                    "thought": "首步LLM未产生有效改动，回退数值策略继续迭代。",
                    "llm_used": False,
                    "error_code": llm_error_code,
                    "combined_score": round(float(ctx.combined_score), 4),
                    "user_prompt": ctx.history[-1].get("user_prompt", ""),
                    "decision_source": "fallback",
                }
            )
            finalize_step_and_collect_event(
                history=ctx.history,
                step_started_at=ctx.step_started_at,
                step_min_ms=ctx.step_min_ms,
                thought="首步LLM无变化，已切换数值步进。",
                event_sink=ctx.domain_events,
                step=ctx.step,
                action="fallback_numeric_update",
                evaluation=ctx.evaluation,
                combined_score=ctx.combined_score,
                llm_used=False,
                error_code=llm_error_code,
                include_error_code=True,
            )
            return {
                "profile": forced_numeric,
                "stop_reason": None,
                "stopped": False,
            }

    action_name = "stop_no_profile_change"
    stop_reason = "profile_converged"
    error_db = ctx.evaluation.get("error_db")
    if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
        action_name = "stop_profile_limit_reached"
        stop_reason = "profile_limit_reached"

    stop_reason = stop_iteration(
        actions=ctx.actions,
        history=ctx.history,
        step=ctx.step,
        action_name=action_name,
        reason=stop_reason,
        combined_score=ctx.combined_score,
        thought=step_reasoning,
        step_started_at=ctx.step_started_at,
        step_min_ms=ctx.step_min_ms,
        event_sink=ctx.domain_events,
        evaluation=ctx.evaluation,
        llm_used=step_llm_used,
        error_code=llm_error_code,
        include_error_code=True,
        extra_action_fields={
            "thought": step_reasoning,
            "llm_used": step_llm_used,
            "error_code": llm_error_code,
            "user_prompt": ctx.history[-1].get("user_prompt", ""),
            "decision_source": decision_source,
        },
    )
    return {
        "profile": ctx.profile,
        "stop_reason": stop_reason,
        "stopped": True,
    }


def stage_commit_or_stop(
    *,
    step: int,
    llm_enabled: bool,
    target_center: float,
    profile: dict[str, float],
    features: dict[str, Any],
    evaluation: dict[str, Any],
    combined_score: float,
    step_started_at: float,
    step_min_ms: int,
    history: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    domain_events: list[dict[str, Any]],
    counters: CounterState,
    numeric_step_fn: Callable[..., dict[str, float]],
    decision_candidate: dict[str, Any],
) -> dict[str, Any]:
    ctx = CommitContext(
        step=step,
        llm_enabled=llm_enabled,
        target_center=target_center,
        profile=profile,
        features=features,
        evaluation=evaluation,
        combined_score=combined_score,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        history=history,
        actions=actions,
        domain_events=domain_events,
        counters=counters,
        numeric_step_fn=numeric_step_fn,
    )

    finish_result = _stop_on_llm_finish(ctx, decision_candidate)
    if finish_result.get("matched"):
        return finish_result

    no_change_result = _stop_or_force_on_no_change(ctx, decision_candidate)
    if no_change_result is not None:
        return no_change_result

    step_reasoning = decision_candidate["step_reasoning"]
    step_llm_used = decision_candidate["step_llm_used"]
    llm_tool_name = decision_candidate["llm_tool_name"]
    llm_tool_args = decision_candidate["llm_tool_args"]
    llm_error_code = decision_candidate["llm_error_code"]
    next_profile = decision_candidate["next_profile"]
    decision_source = decision_candidate.get("decision_source", "numeric")

    action_name = llm_tool_name if llm_enabled and step_llm_used else "numeric_update"
    actions.append(
        {
            "step": step,
            "action": action_name,
            "tool": llm_tool_name,
            "tool_args": llm_tool_args,
            "from": dict(profile),
            "to": dict(next_profile),
            "error_db": evaluation.get("error_db"),
            "thought": step_reasoning,
            "llm_used": step_llm_used,
            "error_code": llm_error_code,
            "combined_score": round(float(combined_score), 4),
            "user_prompt": history[-1].get("user_prompt", ""),
            "decision_source": decision_source,
        }
    )

    finalize_step_and_collect_event(
        history=history,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        thought=step_reasoning,
        event_sink=domain_events,
        step=step,
        action=action_name,
        evaluation=evaluation,
        combined_score=combined_score,
        llm_used=step_llm_used,
        error_code=llm_error_code,
        include_llm_used=True,
        include_error_code=True,
    )

    return {
        "profile": next_profile,
        "stop_reason": None,
        "stopped": False,
    }


__all__ = [
    "init_runtime",
    "stage_evaluate_and_track",
    "stage_try_early_stop",
    "stage_select_strategy_and_candidate",
    "stage_commit_or_stop",
    "finalize_run",
]
