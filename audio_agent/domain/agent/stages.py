"""Agent 调参阶段函数。

按“评估追踪 -> 早停 -> 选策略 -> 应用决策 -> 收尾”组织主流程能力。
"""

from __future__ import annotations

import time
from typing import Any, Callable

import numpy as np

from .helpers import (
    call_numeric_step_compat,
    compute_combined_score,
    compute_step_elapsed_ms,
    ensure_thought,
    profile_changed_significantly,
    relative_improve,
)
from .types import BestState, CounterState, RuntimeState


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
    """收集单步上报事件并写入事件池。"""

    # 组装对外 step 事件，保持字段稳定，便于日志/埋点消费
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
    """补全当前 step 的耗时与 thought，并上报 step 事件。"""

    # 统一在这里收口 step 末尾写入：耗时、思考文本、llm_used 与事件
    step_elapsed_ms = compute_step_elapsed_ms(step_started_at, step_min_ms)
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
    """统一封装“停止本轮迭代”动作并返回停止原因。"""

    # 统一记录 stop 类 action，避免不同分支字段不一致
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
    """根据拟合质量与改进趋势给出早停决策。"""

    # 达标后若波动已很小，优先给出“稳定达标早停”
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

    # 未达标但连续多轮无提升，触发“无改进早停”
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

    # 限制步数与最小时长，避免异常输入导致策略失控
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    # 初始 profile：优先使用请求传入值，否则回退默认模板
    if isinstance(initial_profile, dict) and initial_profile:
        profile = dict(initial_profile)
    else:
        profile = default_profile_fn()
    history: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    domain_events: list[dict[str, Any]] = []

    # 先用原始音频做一次基线评估，初始化 final_* 字段
    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    # 仅当显式开启且 key 非空时启用 LLM
    llm_enabled = bool(use_llm and str(request_api_key or "").strip())

    # best 初值设置为 +inf，便于首步一定能“改善”
    best = BestState(
        score=float("inf"),
        step=0,
        profile=dict(profile),
        features=None,
        evaluation=None,
        applied=applied.copy(),
    )

    counters = CounterState()

    # 这类错误码会计入“LLM 无效输出”统计并触发冷却逻辑
    llm_invalid_error_codes = {
        "llm_invalid_tool_name",
        "llm_invalid_tool_args",
        "llm_parse_failed",
    }

    # 发出启动事件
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
        # 出现更优分数：刷新 best 快照，并重置“无改进计数”
        best.score = combined_score
        best.step = step
        best.profile = dict(profile)
        best.features = features
        best.evaluation = evaluation
        best.applied = applied.copy()
        counters.no_improve_count = 0
    else:
        counters.no_improve_count += 1

    # “good 且改进极小”累积用于稳定达标早停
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

    # history 是每步事实快照：用于回放诊断，不直接承载业务事件语义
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
    """选择下一步 profile（优先 LLM，必要时回退数值策略）。"""

    # 优先走 LLM（若已启用且不在冷却）
    if llm_enabled and llm_cooldown_left <= 0:
        try:
            llm_result = llm_step_fn(
                profile=profile,
                features=features,
                target_center_db=target_center,
                style_id=style_id,
                history=history,
                api_key_override=request_api_key,
                user_prompt=user_prompt,
            )
            return {
                "next_profile": llm_result["next_profile"],
                "step_reasoning": llm_result.get("thought", ""),
                "step_llm_used": bool(llm_result.get("llm_used", False)),
                "llm_tool_name": llm_result.get("tool_name", "adjust_all"),
                "llm_tool_args": llm_result.get("tool_args", {}),
                "llm_error_code": llm_result.get("error_code"),
                "used_exception_fallback": False,
                "cooldown_consumed": False,
            }
        except Exception:
            # LLM 异常时立即回退到数值策略，保证流程可持续推进
            return {
                "next_profile": call_numeric_step_compat(
                    numeric_step_fn,
                    profile,
                    features,
                    target_center,
                    history,
                ),
                "step_reasoning": (
                    "LLM 调用异常，已回退数值公式调参："
                    f"error_db={evaluation.get('error_db')}"
                ),
                "step_llm_used": False,
                "llm_tool_name": "numeric_fallback_on_exception",
                "llm_tool_args": {},
                "llm_error_code": "llm_step_exception",
                "used_exception_fallback": True,
                "cooldown_consumed": False,
            }

    # 未启用 LLM 或冷却中：走数值策略
    next_profile = call_numeric_step_compat(
        numeric_step_fn,
        profile,
        features,
        target_center,
        history,
    )
    if llm_enabled and llm_cooldown_left > 0:
        step_reasoning = (
            "LLM 冷却中，数值公式调参：" f"error_db={evaluation.get('error_db')}"
        )
        cooldown_consumed = True
    else:
        step_reasoning = f"数值公式调参：error_db={evaluation.get('error_db')}"
        cooldown_consumed = False

    return {
        "next_profile": next_profile,
        "step_reasoning": step_reasoning,
        "step_llm_used": False,
        "llm_tool_name": "numeric",
        "llm_tool_args": {},
        "llm_error_code": None,
        "used_exception_fallback": False,
        "cooldown_consumed": cooldown_consumed,
    }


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
    """阶段三：执行策略选择，并维护 LLM 失效计数与冷却窗口。"""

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

    if decision_candidate["used_exception_fallback"]:
        # 异常回退视为一次 LLM 失败，累积到阈值后进入冷却
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2

    if decision_candidate["cooldown_consumed"]:
        # 每消费一轮冷却，计数递减
        counters.llm_cooldown_left -= 1

    # 统一补齐 thought，确保 history 中可读
    step_reasoning = ensure_thought(
        decision_candidate["step_reasoning"],
        llm_used=decision_candidate["step_llm_used"],
        llm_tool_name=decision_candidate["llm_tool_name"],
    )
    history[-1]["thought"] = step_reasoning
    history[-1]["llm_used"] = decision_candidate["step_llm_used"]
    decision_candidate["step_reasoning"] = step_reasoning

    # 根据 error_code 维护 LLM 健康度计数
    llm_error_code = decision_candidate["llm_error_code"]
    if llm_error_code in llm_invalid_error_codes:
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2
    elif decision_candidate["step_llm_used"]:
        # 仅在成功使用 LLM 时重置 invalid 计数
        counters.llm_invalid_count = 0

    return decision_candidate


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
    """阶段四：应用本步决策，产出新 profile 或触发停止。"""

    step_reasoning = decision_candidate["step_reasoning"]
    step_llm_used = decision_candidate["step_llm_used"]
    llm_tool_name = decision_candidate["llm_tool_name"]
    llm_tool_args = decision_candidate["llm_tool_args"]
    llm_error_code = decision_candidate["llm_error_code"]
    next_profile = decision_candidate["next_profile"]

    if llm_enabled and llm_tool_name == "finish":
        # LLM 主动宣布完成，直接停机并记录 finish 动作
        stop_reason = _stop_iteration(
            actions=actions,
            history=history,
            step=step,
            action_name="stop_llm_finish",
            reason="llm_finish",
            combined_score=combined_score,
            thought=step_reasoning,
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
                "thought": step_reasoning,
                "llm_used": step_llm_used,
                "error_code": llm_error_code,
            },
        )
        return {
            "profile": profile,
            "stop_reason": stop_reason,
            "stopped": True,
        }

    changed = profile_changed_significantly(profile, next_profile)
    if not changed:
        if step == 1:
            # 首步无变化时，强制尝试数值策略，避免“起步即收敛”假象
            forced_numeric = call_numeric_step_compat(
                numeric_step_fn,
                profile,
                features,
                target_center,
                history,
            )
            if profile_changed_significantly(profile, forced_numeric):
                counters.forced_numeric_count += 1
                actions.append(
                    {
                        "step": step,
                        "action": "fallback_numeric_update",
                        "reason": "llm_no_change_at_first_step",
                        "from": dict(profile),
                        "to": dict(forced_numeric),
                        "error_db": evaluation.get("error_db"),
                        "thought": ("首步LLM未产生有效改动，回退数值策略继续迭代。"),
                        "llm_used": False,
                        "error_code": llm_error_code,
                        "combined_score": round(float(combined_score), 4),
                        "user_prompt": history[-1].get("user_prompt", ""),
                    }
                )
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
                return {
                    "profile": forced_numeric,
                    "stop_reason": None,
                    "stopped": False,
                }

            # 首步强制数值后仍无变化：继续走下方统一“无变化停止”逻辑
        action_name = "stop_no_profile_change"
        stop_reason = "profile_converged"
        error_db = evaluation.get("error_db")
        if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
            # 偏差仍较大时，将“无变化”解释为已触达参数边界
            action_name = "stop_profile_limit_reached"
            stop_reason = "profile_limit_reached"

        stop_reason = _stop_iteration(
            actions=actions,
            history=history,
            step=step,
            action_name=action_name,
            reason=stop_reason,
            combined_score=combined_score,
            thought=step_reasoning,
            step_started_at=step_started_at,
            step_min_ms=step_min_ms,
            event_sink=domain_events,
            evaluation=evaluation,
            llm_used=step_llm_used,
            error_code=llm_error_code,
            include_error_code=True,
            extra_action_fields={
                "thought": step_reasoning,
                "llm_used": step_llm_used,
                "error_code": llm_error_code,
                "user_prompt": history[-1].get("user_prompt", ""),
            },
        )
        return {
            "profile": profile,
            "stop_reason": stop_reason,
            "stopped": True,
        }

    # 有显著变化：落地 update action，并继续下一轮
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
        }
    )

    _finalize_step_and_collect_event(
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


def finalize_run(runtime: RuntimeState) -> dict[str, Any]:
    """收尾阶段：必要时回滚到最佳步并输出最终结果。"""

    if runtime.best.step > 0 and runtime.best.step != len(runtime.history):
        # 若最后一步不是最佳步，回滚到历史最佳快照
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

    # 统一返回最终调参结果 + 调试信息 + 事件轨迹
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
        },
        "domain_events": runtime.domain_events,
    }
