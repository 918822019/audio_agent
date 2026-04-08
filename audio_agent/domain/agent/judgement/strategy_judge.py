# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/domain/agent/judgement/strategy_judge.py
"""策略判断逻辑：决定本轮使用 LLM 步骤还是数值公式步骤。"""

from __future__ import annotations

from typing import Any, Callable

from ..types import CounterState
from ..utils import call_numeric_step_compat, ensure_thought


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
    """执行 `stage_select_strategy_and_candidate` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    decision_source = "numeric"
    step_llm_used = False
    llm_tool_name = "numeric"
    llm_tool_args: dict[str, Any] = {}
    llm_error_code: Any = None
    used_exception_fallback = False
    cooldown_consumed = False

    if llm_enabled and counters.llm_cooldown_left <= 0:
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
            next_profile = llm_result["next_profile"]
            step_llm_used = bool(llm_result.get("llm_used", False))
            llm_tool_name = llm_result.get("tool_name", "adjust_all")
            llm_tool_args = llm_result.get("tool_args", {})
            llm_error_code = llm_result.get("error_code")
            decision_source = "llm"
            step_reasoning = ensure_thought(
                llm_result.get("thought", ""),
                llm_used=step_llm_used,
                llm_tool_name=llm_tool_name,
            )
        except Exception:
            next_profile = call_numeric_step_compat(
                numeric_step_fn,
                profile,
                features,
                target_center,
                history,
            )
            llm_tool_name = "numeric_fallback_on_exception"
            llm_error_code = "llm_step_exception"
            decision_source = "fallback"
            used_exception_fallback = True
            step_reasoning = ensure_thought(
                f"LLM 调用异常，已回退数值公式调参：error_db={evaluation.get('error_db')}",
                llm_used=False,
                llm_tool_name=llm_tool_name,
            )
    else:
        next_profile = call_numeric_step_compat(
            numeric_step_fn,
            profile,
            features,
            target_center,
            history,
        )
        if llm_enabled and counters.llm_cooldown_left > 0:
            decision_source = "fallback"
            cooldown_consumed = True
            step_reasoning = ensure_thought(
                f"LLM 冷却中，数值公式调参：error_db={evaluation.get('error_db')}",
                llm_used=False,
                llm_tool_name="numeric",
            )
        else:
            step_reasoning = ensure_thought(
                f"数值公式调参：error_db={evaluation.get('error_db')}",
                llm_used=False,
                llm_tool_name="numeric",
            )

    if used_exception_fallback:
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2

    if cooldown_consumed:
        counters.llm_cooldown_left -= 1

    if llm_error_code in llm_invalid_error_codes:
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2
    elif step_llm_used:
        counters.llm_invalid_count = 0

    history[-1]["thought"] = step_reasoning
    history[-1]["llm_used"] = step_llm_used
    history[-1]["decision_summary"] = (
        f"source={decision_source} "
        f"tool={llm_tool_name} "
        f"llm_used={step_llm_used} "
        f"error_code={llm_error_code}"
    )

    return {
        "next_profile": next_profile,
        "step_reasoning": step_reasoning,
        "step_llm_used": step_llm_used,
        "llm_tool_name": llm_tool_name,
        "llm_tool_args": llm_tool_args,
        "llm_error_code": llm_error_code,
        "used_exception_fallback": used_exception_fallback,
        "cooldown_consumed": cooldown_consumed,
        "decision_source": decision_source,
    }
