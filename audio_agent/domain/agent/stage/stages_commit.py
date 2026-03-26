"""Agent 调参阶段：提交决策与停止处理。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from .stages_eventing import finalize_step_and_collect_event, stop_iteration
from ..helpers import call_numeric_step_compat, profile_changed_significantly
from ..types import CounterState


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
    """阶段四：应用本步决策，产出新 profile 或触发停止。"""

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
