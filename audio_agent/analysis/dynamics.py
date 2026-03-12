"""动态范围与电平测量工具"""

from typing import Tuple
import numpy as np


def rms_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """Return RMS level in dBFS (reference `ref`)."""
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    rms = np.sqrt(np.mean(x**2))
    if rms <= 0:
        return -np.inf
    return 20.0 * np.log10(rms / ref)


def peak_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """Return peak level in dBFS."""
    x = np.asarray(signal, dtype=np.float64)
    peak = np.max(np.abs(x))
    if peak <= 0:
        return -np.inf
    return 20.0 * np.log10(peak / ref)


def dynamic_range_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """Estimate simple dynamic range (peak - RMS) in dB."""
    p = peak_db(signal, ref=ref)
    r = rms_db(signal, ref=ref)
    if np.isneginf(p) or np.isneginf(r):
        return 0.0
    return p - r
