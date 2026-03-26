"""Agent 调参阶段：早停判定。"""

from __future__ import annotations

from typing import Any

from .helpers import ensure_thought
from .stages_commit import _stop_iteration
from .types import CounterState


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
