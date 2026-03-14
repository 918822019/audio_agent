from __future__ import annotations

from typing import Any
import numpy as np


def default_agent_profile() -> dict[str, float]:
    return {
        "gain_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
    }


def normalize_agent_profile(profile: dict[str, Any]) -> dict[str, float]:
    out = default_agent_profile()
    out["gain_db"] = max(-30.0, min(20.0, float(profile.get("gain_db", 0.0))))
    out["compressor_ratio"] = max(
        1.0,
        min(8.0, float(profile.get("compressor_ratio", 2.0))),
    )
    out["compressor_threshold_db"] = max(
        -40.0,
        min(-4.0, float(profile.get("compressor_threshold_db", -18.0))),
    )
    out["eq_low_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_low_db", 0.0))),
    )
    out["eq_presence_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_presence_db", 0.0))),
    )
    return out


def apply_soft_compressor(
    audio: np.ndarray,
    ratio: float,
    threshold_db: float,
) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float64)
    ratio = max(1.0, float(ratio))
    threshold = float(10 ** (threshold_db / 20.0))
    abs_arr = np.abs(arr)
    over = abs_arr > threshold
    if not np.any(over):
        return arr

    sign = np.sign(arr[over])
    delta = abs_arr[over] - threshold
    compressed = threshold + (delta / ratio)
    out = arr.copy()
    out[over] = sign * compressed
    return out


def apply_agent_profile(
    audio: np.ndarray,
    profile: dict[str, float],
) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float64)

    gain_db = float(profile.get("gain_db", 0.0))
    gain_linear = float(10 ** (gain_db / 20.0))
    out = arr * gain_linear

    comp_ratio = float(profile.get("compressor_ratio", 2.0))
    comp_threshold = float(profile.get("compressor_threshold_db", -18.0))
    out = apply_soft_compressor(out, comp_ratio, comp_threshold)

    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 0.98:
        out = out / peak * 0.98

    return out


def _adaptive_gain_factor(abs_err: float) -> float:
    if abs_err >= 12.0:
        return 1.0
    if abs_err >= 6.0:
        return 0.8
    if abs_err >= 3.0:
        return 0.6
    if abs_err >= 1.5:
        return 0.45
    return 0.3


def _detect_gain_oscillation(
    history: list[dict[str, Any]] | None,
    current_gain: float,
    predicted_next_gain: float,
) -> bool:
    if not history or len(history) < 2:
        return False
    try:
        prev_gain = float(history[-1].get("profile", {}).get("gain_db", current_gain))
        prev_prev_gain = float(history[-2].get("profile", {}).get("gain_db", prev_gain))
    except Exception:
        return False

    d_prev = prev_gain - prev_prev_gain
    d_now = predicted_next_gain - current_gain
    if abs(d_prev) < 1e-9 or abs(d_now) < 1e-9:
        return False
    return (d_prev > 0 and d_now < 0) or (d_prev < 0 and d_now > 0)


def step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, float]:
    next_profile = dict(profile)

    rms_db = features.get("avg_rms_db")
    if rms_db is not None:
        err = float(target_center_db) - float(rms_db)
        abs_err = abs(err)

        base_step = err * 0.8
        adaptive_factor = _adaptive_gain_factor(abs_err)
        gain_step = base_step * adaptive_factor

        # 基础步长上限
        max_step = 3.0 if abs_err >= 6.0 else (2.0 if abs_err >= 2.0 else 1.0)
        gain_step = max(-max_step, min(max_step, gain_step))

        current_gain = float(next_profile.get("gain_db", 0.0))
        predicted_gain = current_gain + gain_step

        # 振荡抑制：若检测到反向振荡则进一步缩步
        if _detect_gain_oscillation(history, current_gain, predicted_gain):
            gain_step *= 0.5

        # 临近目标再缩步，减少抖动
        if abs_err <= 1.0:
            gain_step *= 0.5

        next_profile["gain_db"] = current_gain + gain_step

    dynamic_span = features.get("dynamic_span_db")
    if dynamic_span is not None:
        dynamic_span = float(dynamic_span)
        if dynamic_span > 18.0:
            # 大动态时也采用自适应：越大调得越快
            span_over = dynamic_span - 18.0
            ratio_step = 0.2 if span_over < 4.0 else (0.35 if span_over < 10.0 else 0.5)
            th_step = 0.6 if span_over < 4.0 else (0.9 if span_over < 10.0 else 1.2)

            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) + ratio_step
            )
            next_profile["compressor_threshold_db"] = (
                float(next_profile.get("compressor_threshold_db", -18.0)) - th_step
            )
        elif dynamic_span < 8.0:
            span_gap = 8.0 - dynamic_span
            ratio_step = 0.12 if span_gap < 3.0 else 0.2
            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) - ratio_step
            )

    return normalize_agent_profile(next_profile)
