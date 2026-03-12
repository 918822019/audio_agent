"""延迟测量：基于互相关估计两个信号间的延迟（参考与记录）。

该模块使用 FFT 加速的互相关来估计参考信号与录制信号之间的样本偏移。
返回值为 `(delay_seconds, delay_samples)`，其中正数表示 `recorded` 相对于 `reference` 的滞后（即 recorded 比 reference 晚）。

使用提示：
- 对于长信号，`max_lag_seconds` 用于限制搜索区间以提高速度和鲁棒性；
- 对于多通道输入，函数会先将通道混合为单声道（通道平均）。
"""

from typing import Tuple
import numpy as np


def estimate_delay(
    reference: np.ndarray,
    recorded: np.ndarray,
    samplerate: float,
    max_lag_seconds: float = 1.0,
) -> Tuple[float, int]:
    """Estimate delay between `reference` and `recorded` using cross-correlation.

    Args:
        reference: 参考信号数组（可多通道）。
        recorded: 录制或捕获的信号数组（可多通道）。
        samplerate: 采样率（Hz）。
        max_lag_seconds: 最大搜索延迟（秒），用于限制互相关的搜索范围。

    Returns:
        (delay_seconds, delay_samples)

    实现说明：使用 FFT 计算互相关（频域乘积），然后只在指定最大延迟范围内查找最大值以确定偏移。
    """
    ref = np.asarray(reference, dtype=np.float64)
    rec = np.asarray(recorded, dtype=np.float64)
    if ref.ndim > 1:
        ref = np.mean(ref, axis=1)
    if rec.ndim > 1:
        rec = np.mean(rec, axis=1)

    # 限制互相关搜索的样本范围
    max_lag = int(max_lag_seconds * samplerate)
    # 选择 FFT 大小为 ref+rec-1 的下一个 2 的幂，便于频域快速卷积
    n = 1 << ((len(ref) + len(rec) - 1) - 1).bit_length()
    # 频域乘积实现互相关（注意 conj 乘积顺序）
    R = np.fft.rfft(ref, n=n)
    S = np.fft.rfft(rec, n=n)
    corr = np.fft.irfft(R * np.conj(S), n=n)
    # 将互相关结果裁剪到 ±max_lag 范围并中心化，方便查找峰值
    corr = np.concatenate([corr[-max_lag:], corr[: max_lag + 1]])
    lag_idx = np.argmax(np.abs(corr)) - max_lag
    # sign convention: positive delay_samples means `recorded` lags behind `reference`
    delay_samples = -lag_idx
    delay_seconds = delay_samples / float(samplerate)
    return delay_seconds, int(delay_samples)
