# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/latency.py
"""延迟估计工具（基于互相关）。

该模块用于估计 reference 与 recorded 两段信号之间的时间偏移。
核心函数：
    estimate_delay(reference, recorded, samplerate, max_lag_seconds=1.0)

输出约定：
- 返回 (delay_seconds, delay_samples)
- 正 delay 表示 recorded 相对 reference 滞后（更晚到达）

实现方法：
- 通过 FFT 计算互相关（频域乘积）；
- 仅在 ±max_lag 范围内搜索峰值，提高速度与鲁棒性；
- 多通道输入自动混为单声道。
"""

from typing import Tuple

import numpy as np


# 函数 `estimate_delay`：自动注释模板，需补充详细说明（Google 风格）。
def estimate_delay(
    reference: np.ndarray,
    recorded: np.ndarray,
    samplerate: float,
    max_lag_seconds: float = 1.0,
) -> Tuple[float, int]:
    """估计两段信号的延迟。

    Args:
        reference:
            参考信号（1-D 或 2-D，多通道会混合）。
        recorded:
            录制信号（1-D 或 2-D，多通道会混合）。
        samplerate:
            采样率（Hz）。
        max_lag_seconds:
            最大搜索延迟（秒）。仅在此范围内找互相关峰值。

    Returns:
        (delay_seconds, delay_samples)

    Notes:
        - 互相关的峰值位置代表最可能对齐点；
        - 这里采用绝对值峰值，以兼容反相场景；
        - 最终符号约定为：
            positive => recorded lags behind reference
    """
    # 转 float64，保证数值稳定。
    ref = np.asarray(reference, dtype=np.float64)
    rec = np.asarray(recorded, dtype=np.float64)

    # 多通道混为单声道。
    if ref.ndim > 1:
        ref = np.mean(ref, axis=1)
    if rec.ndim > 1:
        rec = np.mean(rec, axis=1)

    # 最大搜索范围（样本）。
    max_lag = int(max_lag_seconds * samplerate)

    # FFT 长度：至少覆盖线性互相关长度 len(ref)+len(rec)-1，
    # 并取 2 的幂便于 FFT 加速。
    n_fft = 1 << ((len(ref) + len(rec) - 1) - 1).bit_length()

    # 频域互相关：ifft(FFT(ref) * conj(FFT(rec)))
    ref_f = np.fft.rfft(ref, n=n_fft)
    rec_f = np.fft.rfft(rec, n=n_fft)
    corr = np.fft.irfft(ref_f * np.conj(rec_f), n=n_fft)

    # 将互相关重排为 [-max_lag, ..., 0, ..., +max_lag] 区间，
    # 便于在受限窗口内搜索峰值。
    corr = np.concatenate([corr[-max_lag:], corr[: max_lag + 1]])

    # 取绝对值峰值，兼容可能的反相输入。
    lag_idx = np.argmax(np.abs(corr)) - max_lag

    # 符号修正：约定“正值表示 recorded 更晚”。
    delay_samples = -lag_idx
    delay_seconds = delay_samples / float(samplerate)

    return delay_seconds, int(delay_samples)
