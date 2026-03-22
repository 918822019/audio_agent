"""Agent 调参流程的通用辅助函数。"""

from __future__ import annotations

import time
from typing import Any, Callable

import numpy as np


def to_float(value: Any) -> float | None:
    """安全转换为有限浮点数；失败或非有限值返回 None。"""

    try:
        v = float(value)
    except Exception:
        return None
    if not np.isfinite(v):
        return None
    return v


def compute_combined_score(
    *,
    features: dict[str, Any],
    evaluation: dict[str, Any],
    target_center: float,
    eq_target: dict[str, float] | None = None,
) -> float:
    """计算综合评分（越低越好）。

    由响度偏差、动态范围惩罚、峰值惩罚与 EQ 偏差惩罚构成。
    """

    w_loudness = 1.0
    w_dynamic = 0.4
    w_peak = 8.0
    w_eq = 0.5

    rms_db = to_float(features.get("avg_rms_db"))
    peak_db = to_float(features.get("peak_db"))
    dynamic_span_db = to_float(features.get("dynamic_span_db"))

    error_db = to_float(evaluation.get("error_db"))
    if error_db is None:
        if rms_db is not None:
            error_db = float(target_center) - rms_db
        else:
            error_db = 60.0

    loudness_term = abs(float(error_db))

    dynamic_term = 0.0
    if dynamic_span_db is not None and dynamic_span_db > 18.0:
        dynamic_term = dynamic_span_db - 18.0

    peak_term = 0.0
    if peak_db is not None and peak_db > -1.0:
        peak_term = peak_db + 1.0

    # 频段平衡惩罚：低频/高频偏离 EQ 目标越远，score 越高
    eq_term = 0.0
    _eq_target = eq_target or evaluation.get("eq_target")
    if _eq_target and isinstance(_eq_target, dict):
        low_mid = to_float(evaluation.get("low_mid_balance_db"))
        high_mid = to_float(evaluation.get("high_mid_balance_db"))
        target_low = float(_eq_target.get("eq_low_db", 0.0))
        target_pres = float(_eq_target.get("eq_presence_db", 0.0))
        if low_mid is not None:
            eq_term += abs(low_mid - target_low)
        if high_mid is not None:
            eq_term += abs(high_mid - target_pres)

    score = (
        w_loudness * loudness_term
        + w_dynamic * dynamic_term
        + w_peak * peak_term
        + w_eq * eq_term
    )
    return float(score)


def relative_improve(prev_best: float, current: float) -> float:
    """计算相对改进比例。"""

    if not np.isfinite(prev_best):
        return 1.0
    denom = max(abs(prev_best), 1e-9)
    return (prev_best - current) / denom


def profile_changed_significantly(
    old_profile: dict[str, Any],
    new_profile: dict[str, Any],
    *,
    eps_gain_db: float = 0.05,
    eps_ratio: float = 0.02,
    eps_threshold_db: float = 0.05,
    eps_eq_db: float = 0.03,
) -> bool:
    """判断两组 profile 参数是否有“显著变化”。"""

    def _f(d: dict[str, Any], k: str, default: float) -> float:
        try:
            return float(d.get(k, default))
        except Exception:
            return float(default)

    if (
        abs(_f(new_profile, "gain_db", 0.0) - _f(old_profile, "gain_db", 0.0))
        > eps_gain_db
    ):
        return True
    if (
        abs(
            _f(new_profile, "compressor_ratio", 2.0)
            - _f(old_profile, "compressor_ratio", 2.0)
        )
        > eps_ratio
    ):
        return True
    if (
        abs(
            _f(new_profile, "compressor_threshold_db", -18.0)
            - _f(old_profile, "compressor_threshold_db", -18.0)
        )
        > eps_threshold_db
    ):
        return True
    if (
        abs(_f(new_profile, "eq_low_db", 0.0) - _f(old_profile, "eq_low_db", 0.0))
        > eps_eq_db
    ):
        return True
    if (
        abs(
            _f(new_profile, "eq_presence_db", 0.0)
            - _f(old_profile, "eq_presence_db", 0.0)
        )
        > eps_eq_db
    ):
        return True
    return False


def call_numeric_step_compat(
    numeric_step_fn: Callable[..., dict[str, float]],
    profile: dict[str, float],
    features: dict[str, Any],
    target_center: float,
    history: list[dict[str, Any]],
) -> dict[str, float]:
    """兼容调用数值调参函数。

    优先传 `history`，若旧实现不支持该参数则自动回退旧签名。
    """

    try:
        return numeric_step_fn(
            profile,
            features,
            target_center,
            history=history,
        )
    except TypeError as e:
        msg = str(e)
        if "unexpected keyword argument 'history'" in msg:
            return numeric_step_fn(profile, features, target_center)
        raise


def ensure_thought(
    thought: Any,
    *,
    llm_used: bool,
    llm_tool_name: str,
) -> str:
    """确保每一步都有可展示的 thought 文本。"""

    t = ""
    if thought is not None:
        t = str(thought).strip()
    if t:
        return t
    if llm_used:
        return f"LLM 未返回推理过程，已按工具 {llm_tool_name} 执行。"
    return "数值公式调参。"


def compute_step_elapsed_ms(
    step_started_at: float,
    step_min_ms: int,
) -> float:
    """计算单步耗时，并保证不低于最小时长限制。"""

    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
        time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
        step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    return round(step_elapsed_ms, 2)
