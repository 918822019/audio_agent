"""Agent 调参阶段：下一步 profile 选择（LLM/数值）。"""

from __future__ import annotations

from typing import Any, Callable

from ..helpers import call_numeric_step_compat, ensure_thought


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


def select_next_profile(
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
