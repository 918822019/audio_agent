# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/domain/agent/utils.py
"""Agent 调参通用工具函数。"""

from __future__ import annotations

import math
import time
from typing import Any, Callable


def to_float(value: Any, default: float = 0.0) -> float:
    """执行 `to_float` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
        default (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        if value is None:
            raise TypeError("value is None")
        return float(value)
    except (TypeError, ValueError):
        return float(default)


def call_numeric_step_compat(
    numeric_step_fn: Callable[..., dict[str, float]],
    profile: dict[str, float],
    features: dict[str, Any],
    target_center: float,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, float]:
    """执行 `call_numeric_step_compat` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        numeric_step_fn (Any): 参数说明。
        profile (Any): 参数说明。
        features (Any): 参数说明。
        target_center (Any): 参数说明。
        history (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    call_variants = (
        lambda: numeric_step_fn(
            profile=profile,
            features=features,
            target_center_db=target_center,
            history=history,
        ),
        lambda: numeric_step_fn(
            profile=profile,
            features=features,
            target_center=target_center,
            history=history,
        ),
        lambda: numeric_step_fn(
            profile,
            features,
            target_center,
            history=history,
        ),
        lambda: numeric_step_fn(profile, features, target_center, history),
        lambda: numeric_step_fn(profile, features, target_center),
    )

    last_type_error: TypeError | None = None
    for invoke in call_variants:
        try:
            result = invoke()
        except TypeError as exc:
            last_type_error = exc
            continue

        if result is None:
            return dict(profile)
        if isinstance(result, dict):
            return dict(result)
        return dict(result)

    if last_type_error is not None:
        raise last_type_error
    return dict(profile)


# 函数 `compute_combined_score`：自动注释模板，需补充详细说明（Google 风格）。
def compute_combined_score(
    features: dict[str, Any], evaluation: dict[str, Any], target_center: float
) -> float:
    """以响度误差为主，叠加轻量 fit 惩罚，保证分数可比较。"""

    error_db = evaluation.get("error_db")
    if isinstance(error_db, (int, float)):
        error_score = abs(float(error_db))
    else:
        rms_db = features.get("avg_rms_db")
        if not isinstance(rms_db, (int, float)):
            return float("inf")
        error_score = abs(float(target_center) - float(rms_db))

    fit_penalty = {
        "good": 0.0,
        "ok": 0.15,
        "warn": 0.35,
        "bad": 0.6,
    }.get(str(evaluation.get("fit") or ""), 0.5)

    return error_score + fit_penalty


def compute_step_elapsed_ms(step_started_at: float, step_min_ms: int) -> float:
    """计算step elapsed ms。自动生成注释，请校验并补充。
    
    Args:
        step_started_at (Any): 参数说明。
        step_min_ms (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    wait_ms = max(0.0, float(step_min_ms) - elapsed_ms)
    if wait_ms > 0:
        time.sleep(wait_ms / 1000.0)
        elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    return elapsed_ms


def ensure_thought(thought: Any, *, llm_used: bool, llm_tool_name: str) -> str:
    """执行 `ensure_thought` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        thought (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    text = str(thought or "").strip()
    if text:
        return text

    tool_name = str(llm_tool_name or "numeric").strip() or "numeric"
    if llm_used:
        if tool_name == "finish":
            return "LLM 判断当前结果已达标，结束本轮调优。"
        return f"LLM 已给出下一步调优建议，采用工具 {tool_name}。"

    if tool_name.startswith("numeric"):
        return "数值策略已生成下一步调优参数。"
    return f"已采用 {tool_name} 生成下一步调优参数。"


def profile_changed_significantly(
    before_profile: dict[str, float],
    after_profile: dict[str, Any] | None,
    *,
    tolerance: float = 1e-4,
) -> bool:
    """执行 `profile_changed_significantly` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        before_profile (Any): 参数说明。
        after_profile (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not isinstance(after_profile, dict):
        return False

    for key in set(before_profile) | set(after_profile):
        before = before_profile.get(key)
        after = after_profile.get(key)
        if isinstance(before, (int, float)) or isinstance(after, (int, float)):
            if abs(to_float(before, 0.0) - to_float(after, 0.0)) > tolerance:
                return True
            continue
        if before != after:
            return True
    return False


def relative_improve(previous_score: float, current_score: float) -> float:
    """执行 `relative_improve` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        previous_score (Any): 参数说明。
        current_score (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not math.isfinite(previous_score):
        return 1.0 if math.isfinite(current_score) else 0.0

    baseline = max(abs(float(previous_score)), 1e-6)
    return (float(previous_score) - float(current_score)) / baseline


__all__ = [
    "to_float",
    "call_numeric_step_compat",
    "compute_combined_score",
    "compute_step_elapsed_ms",
    "ensure_thought",
    "profile_changed_significantly",
    "relative_improve",
]
