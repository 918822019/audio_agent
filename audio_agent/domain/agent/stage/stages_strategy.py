"""Agent 调参阶段：策略选择与状态更新。"""

from __future__ import annotations

from typing import Any, Callable

from ..helpers import ensure_thought
from ..types import CounterState
from .stages_strategy_select import select_next_profile
from .stages_strategy_state import (
    apply_strategy_history_debug,
    update_strategy_counters,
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
    """阶段三：执行策略选择，并维护 LLM 计数与调试信息。"""

    decision_candidate = select_next_profile(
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

    update_strategy_counters(
        counters=counters,
        decision_candidate=decision_candidate,
        llm_invalid_error_codes=llm_invalid_error_codes,
    )

    apply_strategy_history_debug(
        history=history,
        decision_candidate=decision_candidate,
    )

    decision_candidate["step_reasoning"] = ensure_thought(
        decision_candidate.get("step_reasoning", ""),
        llm_used=bool(decision_candidate.get("step_llm_used", False)),
        llm_tool_name=str(decision_candidate.get("llm_tool_name", "numeric")),
    )

    return decision_candidate
