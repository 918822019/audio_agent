# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/features/common.py
from __future__ import annotations

from typing import SupportsFloat

import numpy as np


_EPS = 1e-20


def _safe_float(x: SupportsFloat, default: float = 0.0) -> float:
    """执行 `_safe_float` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        x (Any): 参数说明。
        default (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    v = float(x)
    if not np.isfinite(v):
        return default
    return v


def _to_mono_float64(signal: np.ndarray) -> np.ndarray:
    """执行 `_to_mono_float64` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim == 0:
        x = x.reshape(1)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    if x.size == 0:
        return np.zeros(1, dtype=np.float64)
    return x


def _to_stereo_float64(signal: np.ndarray) -> np.ndarray:
    """执行 `_to_stereo_float64` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim == 0:
        x = x.reshape(1, 1)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    elif x.ndim == 2 and x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    if x.shape[0] == 0:
        x = np.zeros((1, 2), dtype=np.float64)
    return x


def _frame_signal(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
) -> np.ndarray:
    """执行 `_frame_signal` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frame_size = max(1, int(frame_size))
    hop = max(1, int(hop))

    x = _to_mono_float64(signal)
    n = x.shape[0]

    if n < frame_size:
        pad = np.zeros(frame_size, dtype=np.float64)
        pad[:n] = x
        return pad[None, :]

    frames = []
    for i in range(0, n - frame_size + 1, hop):
        frames.append(x[i : i + frame_size])
    if not frames:
        pad = np.zeros(frame_size, dtype=np.float64)
        pad[: min(n, frame_size)] = x[: min(n, frame_size)]
        return pad[None, :]
    return np.stack(frames, axis=0)


def _frame_rms(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
) -> np.ndarray:
    """执行 `_frame_rms` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    return np.sqrt(np.mean(frames * frames, axis=1))
