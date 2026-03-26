"""Agent 调参阶段：策略选择。"""

from __future__ import annotations

from typing import Any, Callable

from ..helpers import call_numeric_step_compat, ensure_thought
from ..types import CounterState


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
    """阶段三：执行策略选择，并维护 LLM 计数与调试信息。"""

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
