"""Agent 调参阶段：策略选择。"""

from __future__ import annotations

from typing import Any, Callable

from .stages_strategy_select import select_next_profile
from .stages_strategy_state import (
    apply_strategy_history_debug,
    update_strategy_counters,
)
from ..types import CounterState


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

    # 先拿到候选决策（LLM / numeric / fallback）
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

    # 更新策略计数器（invalid 次数、cooldown 递减等）
    update_strategy_counters(
        counters=counters,
        decision_candidate=decision_candidate,
        llm_invalid_error_codes=llm_invalid_error_codes,
    )

    # 写入简化调试信息，便于直接看 history 判读每步来源
    apply_strategy_history_debug(
        history=history,
        decision_candidate=decision_candidate,
    )

    return decision_candidate
