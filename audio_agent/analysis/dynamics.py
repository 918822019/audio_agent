"""动态范围与电平测量工具。

包含常用电平量度函数：RMS（以 dBFS 表示）、峰值（dBFS）以及简单的动态范围估计。

注意：这些函数期望输入为线性 PCM 样本（浮点），参考值 `ref` 用于将线性幅值转换为 dBFS（默认 `ref=1.0` 表示满刻度 1.0）。
"""

from typing import Tuple
import numpy as np


def rms_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """Return RMS level in dBFS (reference `ref`).

    Args:
        signal: 1-D 或 2-D numpy 数组。多通道将被混合为单声道（通道平均）。
        ref: 参考幅值，计算 dB 时使用 `20*log10(rms/ref)`。

    Returns:
        RMS 电平（dB）。当 RMS 为 0 时返回 -inf。
    """
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    rms = np.sqrt(np.mean(x**2))
    if rms <= 0:
        return -np.inf
    return 20.0 * np.log10(rms / ref)


def peak_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """Return peak level in dBFS.

    Args and returns 与 `rms_db` 类似，但基于样本的峰值（最大绝对值）。
    """
    x = np.asarray(signal, dtype=np.float64)
    peak = np.max(np.abs(x))
    if peak <= 0:
        return -np.inf
    return 20.0 * np.log10(peak / ref)


def dynamic_range_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """Estimate simple dynamic range (peak - RMS) in dB.

    这是一个简单的估计：`peak_db - rms_db`。在噪声或包含裁剪的信号中该量可能误导性较大，
    仅用于快速评估信号的瞬时动态范围。
    """
    p = peak_db(signal, ref=ref)
    r = rms_db(signal, ref=ref)
    if np.isneginf(p) or np.isneginf(r):
        return 0.0
    return p - r
