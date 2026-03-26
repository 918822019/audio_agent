"""Agent 调参阶段：策略状态更新与调试摘要。"""

from __future__ import annotations

from ..helpers import ensure_thought
from ..types import CounterState


def update_strategy_counters(
    *,
    counters: CounterState,
    decision_candidate: dict[str, object],
    llm_invalid_error_codes: set[str],
) -> None:
    """根据本步策略结果更新 LLM 相关计数器。"""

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


def apply_strategy_history_debug(
    *,
    history: list[dict[str, object]],
    decision_candidate: dict[str, object],
) -> None:
    """将策略阶段的关键信息写回 history，降低调试心智负担。"""

    step_reasoning = ensure_thought(
        decision_candidate.get("step_reasoning", ""),
        llm_used=bool(decision_candidate.get("step_llm_used", False)),
        llm_tool_name=str(decision_candidate.get("llm_tool_name", "numeric")),
    )
    history[-1]["thought"] = step_reasoning
    history[-1]["llm_used"] = bool(decision_candidate.get("step_llm_used", False))
    decision_candidate["step_reasoning"] = step_reasoning

    history[-1]["decision_summary"] = (
        f"source={decision_candidate.get('decision_source')} "
        f"tool={decision_candidate.get('llm_tool_name')} "
        f"llm_used={decision_candidate.get('step_llm_used')} "
        f"error_code={decision_candidate.get('llm_error_code')}"
    )
