"""Agent 调参阶段：提交决策与停止处理。"""

from __future__ import annotations

from typing import Any, Callable

from .helpers import call_numeric_step_compat, profile_changed_significantly
from .stages_eventing import finalize_step_and_collect_event, stop_iteration
from .types import CounterState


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
    decision_source = decision_candidate.get("decision_source", "numeric")

    # LLM 显式 finish：直接停止
    if llm_enabled and llm_tool_name == "finish":
        stop_reason = stop_iteration(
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
                "decision_source": "llm",
            },
        )
        return {
            "profile": profile,
            "stop_reason": stop_reason,
            "stopped": True,
        }

    changed = profile_changed_significantly(profile, next_profile)
    if not changed:
        # 首步无变化：强制 numeric 再尝试一次，避免“假收敛”
        if step == 1:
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
                        "thought": "首步LLM未产生有效改动，回退数值策略继续迭代。",
                        "llm_used": False,
                        "error_code": llm_error_code,
                        "combined_score": round(float(combined_score), 4),
                        "user_prompt": history[-1].get("user_prompt", ""),
                        "decision_source": "fallback",
                    }
                )
                finalize_step_and_collect_event(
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

        # 非首步或强制后仍无变化：按收敛/触顶停止
        action_name = "stop_no_profile_change"
        stop_reason = "profile_converged"
        error_db = evaluation.get("error_db")
        if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
            action_name = "stop_profile_limit_reached"
            stop_reason = "profile_limit_reached"

        stop_reason = stop_iteration(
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
                "decision_source": decision_source,
            },
        )
        return {
            "profile": profile,
            "stop_reason": stop_reason,
            "stopped": True,
        }

    # 有改动：正常提交本步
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
