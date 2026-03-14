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


def step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
) -> dict[str, float]:
    next_profile = dict(profile)

    rms_db = features.get("avg_rms_db")
    if rms_db is not None:
        err = float(target_center_db) - float(rms_db)
        gain_step = max(-3.0, min(3.0, err * 0.8))
        next_profile["gain_db"] = float(next_profile.get("gain_db", 0.0)) + gain_step

    dynamic_span = features.get("dynamic_span_db")
    if dynamic_span is not None:
        dynamic_span = float(dynamic_span)
        if dynamic_span > 18.0:
            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) + 0.4
            )
            next_profile["compressor_threshold_db"] = (
                float(next_profile.get("compressor_threshold_db", -18.0)) - 1.0
            )
        elif dynamic_span < 8.0:
            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) - 0.2
            )

    return normalize_agent_profile(next_profile)
