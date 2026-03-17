from __future__ import annotations

from typing import Any, Callable
import logging
import numpy as np
import time


logger = logging.getLogger(__name__)


def _to_float(value: Any) -> float | None:
    try:
        v = float(value)
    except Exception:
        return None
    if not np.isfinite(v):
        return None
    return v


def _compute_combined_score(
    *,
    features: dict[str, Any],
    evaluation: dict[str, Any],
    target_center: float,
) -> float:
    w_loudness = 1.0
    w_dynamic = 0.4
    w_peak = 8.0

    rms_db = _to_float(features.get("avg_rms_db"))
    peak_db = _to_float(features.get("peak_db"))
    dynamic_span_db = _to_float(features.get("dynamic_span_db"))

    error_db = _to_float(evaluation.get("error_db"))
    if error_db is None:
        if rms_db is not None:
            error_db = float(target_center) - rms_db
        else:
            error_db = 60.0

    loudness_term = abs(float(error_db))

    dynamic_term = 0.0
    if dynamic_span_db is not None and dynamic_span_db > 18.0:
        dynamic_term = dynamic_span_db - 18.0

    peak_term = 0.0
    if peak_db is not None and peak_db > -1.0:
        peak_term = peak_db + 1.0

    score = w_loudness * loudness_term + w_dynamic * dynamic_term + w_peak * peak_term
    return float(score)


def _relative_improve(prev_best: float, current: float) -> float:
    if not np.isfinite(prev_best):
        return 1.0
    denom = max(abs(prev_best), 1e-9)
    return (prev_best - current) / denom


def _profile_changed_significantly(
    old_profile: dict[str, Any],
    new_profile: dict[str, Any],
    *,
    eps_gain_db: float = 0.05,
    eps_ratio: float = 0.02,
    eps_threshold_db: float = 0.05,
    eps_eq_db: float = 0.03,
) -> bool:
    def _f(d: dict[str, Any], k: str, default: float) -> float:
        try:
            return float(d.get(k, default))
        except Exception:
            return float(default)

    if (
        abs(_f(new_profile, "gain_db", 0.0) - _f(old_profile, "gain_db", 0.0))
        > eps_gain_db
    ):
        return True
    if (
        abs(
            _f(new_profile, "compressor_ratio", 2.0)
            - _f(old_profile, "compressor_ratio", 2.0)
        )
        > eps_ratio
    ):
        return True
    if (
        abs(
            _f(new_profile, "compressor_threshold_db", -18.0)
            - _f(old_profile, "compressor_threshold_db", -18.0)
        )
        > eps_threshold_db
    ):
        return True
    if (
        abs(_f(new_profile, "eq_low_db", 0.0) - _f(old_profile, "eq_low_db", 0.0))
        > eps_eq_db
    ):
        return True
    if (
        abs(
            _f(new_profile, "eq_presence_db", 0.0)
            - _f(old_profile, "eq_presence_db", 0.0)
        )
        > eps_eq_db
    ):
        return True
    return False


def _call_numeric_step_compat(
    numeric_step_fn: Callable[..., dict[str, float]],
    profile: dict[str, float],
    features: dict[str, Any],
    target_center: float,
    history: list[dict[str, Any]],
) -> dict[str, float]:
    try:
        return numeric_step_fn(profile, features, target_center, history=history)
    except TypeError as e:
        msg = str(e)
        if "unexpected keyword argument 'history'" in msg:
            return numeric_step_fn(profile, features, target_center)
        raise


def _ensure_thought(thought: Any, *, llm_used: bool, llm_tool_name: str) -> str:
    t = ""
    if thought is not None:
        t = str(thought).strip()
    if t:
        return t
    if llm_used:
        return f"LLM 未返回推理过程，已按工具 {llm_tool_name} 执行。"
    return "数值公式调参。"


def _compute_step_elapsed_ms(step_started_at: float, step_min_ms: int) -> float:
    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
        time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
        step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    return round(step_elapsed_ms, 2)


def _collect_upload_tune_step_event(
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


def _finalize_step_and_collect_event(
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
    step_elapsed_ms = _compute_step_elapsed_ms(step_started_at, step_min_ms)
    history[-1]["step_elapsed_ms"] = step_elapsed_ms
    history[-1]["thought"] = thought
    if llm_used is not None:
        history[-1]["llm_used"] = bool(llm_used)

    _collect_upload_tune_step_event(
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


def _stop_iteration(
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

    _finalize_step_and_collect_event(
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
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
) -> dict[str, Any]:
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    profile = default_profile_fn()
    history: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    domain_events: list[dict[str, Any]] = []

    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    best_score = float("inf")
    best_step = 0
    best_profile = dict(profile)
    best_features: dict[str, Any] | None = None
    best_evaluation: dict[str, Any] | None = None
    best_applied = applied.copy()

    no_improve_count = 0
    good_small_fluct_count = 0
    stop_reason = "max_steps_reached"

    llm_invalid_count = 0
    forced_numeric_count = 0
    llm_cooldown_left = 0
    llm_invalid_error_codes = {
        "llm_invalid_tool_name",
        "llm_invalid_tool_args",
        "llm_parse_failed",
    }

    llm_enabled = bool(use_llm and str(request_api_key or "").strip())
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

    for step in range(1, steps + 1):
        step_started_at = time.perf_counter()

        applied = apply_profile_fn(audio_data, profile)
        features = extract_features_fn(applied, samplerate)
        evaluation = evaluate_step_fn(features, target_center)

        combined_score = _compute_combined_score(
            features=features,
            evaluation=evaluation,
            target_center=target_center,
        )

        step_thought = ""
        step_llm_used = False

        prev_best = best_score
        improved = combined_score < best_score
        improve_ratio = _relative_improve(prev_best, combined_score)

        if improved:
            best_score = combined_score
            best_step = step
            best_profile = dict(profile)
            best_features = features
            best_evaluation = evaluation
            best_applied = applied.copy()
            no_improve_count = 0
        else:
            no_improve_count += 1

        if evaluation.get("fit") == "good":
            if abs(improve_ratio) < 0.01:
                good_small_fluct_count += 1
            else:
                good_small_fluct_count = 0
        else:
            good_small_fluct_count = 0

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
            }
        )

        final_features = features
        final_evaluation = evaluation

        early_stop = _early_stop_decision(
            evaluation=evaluation,
            good_small_fluct_count=good_small_fluct_count,
            no_improve_count=no_improve_count,
        )
        if early_stop is not None:
            action_name, stop_reason, step_thought = early_stop
            thought = _ensure_thought(
                step_thought,
                llm_used=False,
                llm_tool_name="numeric",
            )
            stop_reason = _stop_iteration(
                actions=actions,
                history=history,
                step=step,
                action_name=action_name,
                reason=stop_reason,
                combined_score=combined_score,
                thought=thought,
                step_started_at=step_started_at,
                step_min_ms=step_min_ms,
                event_sink=domain_events,
                evaluation=evaluation,
            )
            break

        llm_tool_name = "numeric"
        llm_tool_args = {}
        llm_error_code = None

        if llm_enabled and llm_cooldown_left <= 0:
            try:
                llm_result = llm_step_fn(
                    profile=profile,
                    features=features,
                    target_center_db=target_center,
                    style_id=style_id,
                    history=history,
                    api_key_override=request_api_key,
                )
                next_profile = llm_result["next_profile"]
                step_thought = llm_result.get("thought", "")
                step_llm_used = bool(llm_result.get("llm_used", False))
                llm_tool_name = llm_result.get("tool_name", "adjust_all")
                llm_tool_args = llm_result.get("tool_args", {})
                llm_error_code = llm_result.get("error_code")
            except Exception:
                next_profile = _call_numeric_step_compat(
                    numeric_step_fn, profile, features, target_center, history
                )
                step_thought = (
                    f"LLM 调用异常，已回退数值公式调参：error_db={evaluation.get('error_db')}"
                )
                step_llm_used = False
                llm_tool_name = "numeric_fallback_on_exception"
                llm_tool_args = {}
                llm_error_code = "llm_step_exception"
                llm_invalid_count += 1
                if llm_invalid_count >= 2:
                    llm_cooldown_left = 2
        else:
            next_profile = _call_numeric_step_compat(
                numeric_step_fn, profile, features, target_center, history
            )
            if llm_enabled and llm_cooldown_left > 0:
                llm_cooldown_left -= 1
                step_thought = (
                    f"LLM 冷却中，数值公式调参：error_db={evaluation.get('error_db')}"
                )
            else:
                step_thought = f"数值公式调参：error_db={evaluation.get('error_db')}"
            llm_tool_name = "numeric"
            llm_tool_args = {}
            llm_error_code = None

        step_thought = _ensure_thought(
            step_thought, llm_used=step_llm_used, llm_tool_name=llm_tool_name
        )
        history[-1]["thought"] = step_thought
        history[-1]["llm_used"] = step_llm_used

        if llm_error_code in llm_invalid_error_codes:
            llm_invalid_count += 1
            if llm_invalid_count >= 2:
                llm_cooldown_left = 2
        elif step_llm_used:
            llm_invalid_count = 0

        if llm_enabled and llm_tool_name == "finish":
            action_name = "stop_llm_finish"
            stop_reason = "llm_finish"
            stop_reason = _stop_iteration(
                actions=actions,
                history=history,
                step=step,
                action_name=action_name,
                reason=stop_reason,
                combined_score=combined_score,
                thought=step_thought,
                step_started_at=step_started_at,
                step_min_ms=step_min_ms,
                event_sink=domain_events,
                evaluation=evaluation,
                llm_used=step_llm_used,
                error_code=llm_error_code,
                include_error_code=True,
                extra_action_fields={
                    "tool": llm_tool_name,
                    "reason": str(llm_tool_args.get("reason", "LLM 主动判断达标")),
                    "thought": step_thought,
                    "llm_used": step_llm_used,
                    "error_code": llm_error_code,
                },
            )
            break

        changed = _profile_changed_significantly(profile, next_profile)

        if not changed:
            if step == 1:
                forced_numeric = _call_numeric_step_compat(
                    numeric_step_fn, profile, features, target_center, history
                )
                forced_changed = _profile_changed_significantly(profile, forced_numeric)
                if forced_changed:
                    forced_numeric_count += 1
                    actions.append(
                        {
                            "step": step,
                            "action": "fallback_numeric_update",
                            "reason": "llm_no_change_at_first_step",
                            "from": dict(profile),
                            "to": dict(forced_numeric),
                            "error_db": evaluation.get("error_db"),
                            "thought": "首步LLM未产生有效改动，回退数值策略继续迭代。",
                            "llm_used": False,
                            "error_code": llm_error_code,
                            "combined_score": round(float(combined_score), 4),
                        }
                    )
                    profile = forced_numeric

                    _finalize_step_and_collect_event(
                        history=history,
                        step_started_at=step_started_at,
                        step_min_ms=step_min_ms,
                        thought="首步LLM无变化，已切换数值步进。",
                        event_sink=domain_events,
                        step=step,
                        action="fallback_numeric_update",
                        evaluation=evaluation,
                        combined_score=combined_score,
                        llm_used=False,
                        error_code=llm_error_code,
                        include_error_code=True,
                    )
                    continue

            action_name = "stop_no_profile_change"
            stop_reason = "profile_converged"

            error_db = evaluation.get("error_db")
            if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
                action_name = "stop_profile_limit_reached"
                stop_reason = "profile_limit_reached"

            stop_reason = _stop_iteration(
                actions=actions,
                history=history,
                step=step,
                action_name=action_name,
                reason=stop_reason,
                combined_score=combined_score,
                thought=step_thought,
                step_started_at=step_started_at,
                step_min_ms=step_min_ms,
                event_sink=domain_events,
                evaluation=evaluation,
                llm_used=step_llm_used,
                error_code=llm_error_code,
                include_error_code=True,
                extra_action_fields={
                    "thought": step_thought,
                    "llm_used": step_llm_used,
                    "error_code": llm_error_code,
                },
            )
            break

        action_name = (
            llm_tool_name if llm_enabled and step_llm_used else "numeric_update"
        )
        actions.append(
            {
                "step": step,
                "action": action_name,
                "tool": llm_tool_name,
                "tool_args": llm_tool_args,
                "from": dict(profile),
                "to": dict(next_profile),
                "error_db": evaluation.get("error_db"),
                "thought": step_thought,
                "llm_used": step_llm_used,
                "error_code": llm_error_code,
                "combined_score": round(float(combined_score), 4),
            }
        )
        profile = next_profile

        _finalize_step_and_collect_event(
            history=history,
            step_started_at=step_started_at,
            step_min_ms=step_min_ms,
            thought=step_thought,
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

    if best_step > 0 and best_step != len(history):
        actions.append(
            {
                "step": len(history),
                "action": "rollback_to_best",
                "reason": "best_checkpoint_selected",
                "best_step": int(best_step),
                "best_score": (
                    round(float(best_score), 4) if np.isfinite(best_score) else None
                ),
            }
        )
        profile = dict(best_profile)
        applied = best_applied
        if best_features is not None:
            final_features = best_features
        if best_evaluation is not None:
            final_evaluation = best_evaluation

    total_elapsed_ms = (time.perf_counter() - started_at) * 1000.0

    domain_events.append(
        {
            "event_type": "upload_tune_completed",
            "payload": {
                "steps": len(history),
                "fit": final_evaluation.get("fit") if final_evaluation else None,
                "best_score": (
                    round(float(best_score), 4) if np.isfinite(best_score) else None
                ),
                "best_step": int(best_step),
                "stop_reason": stop_reason,
                "total_elapsed_ms": round(total_elapsed_ms, 2),
                "llm_invalid_count": int(llm_invalid_count),
                "forced_numeric_count": int(forced_numeric_count),
            },
        }
    )

    return {
        "applied_audio": applied,
        "profile": profile,
        "history": history,
        "actions": actions,
        "final_features": final_features,
        "final_evaluation": final_evaluation,
        "best_score": float(best_score) if np.isfinite(best_score) else None,
        "best_step": int(best_step),
        "steps": steps,
        "step_min_ms": step_min_ms,
        "stop_reason": stop_reason,
        "total_elapsed_ms": total_elapsed_ms,
        "agent_debug": {
            "llm_invalid_count": int(llm_invalid_count),
            "forced_numeric_count": int(forced_numeric_count),
            "llm_cooldown_left": int(max(0, llm_cooldown_left)),
        },
        "domain_events": domain_events,
    }
