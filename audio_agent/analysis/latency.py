"""延迟测量：基于互相关估计两个信号间的延迟（参考与记录）。"""

from typing import Tuple
import numpy as np


def estimate_delay(
    reference: np.ndarray,
    recorded: np.ndarray,
    samplerate: float,
    max_lag_seconds: float = 1.0,
) -> Tuple[float, int]:
    """Estimate delay between `reference` and `recorded` using cross-correlation.

    Returns (delay_seconds, delay_samples). Positive delay means `recorded` lags behind `reference`.
    """
    ref = np.asarray(reference, dtype=np.float64)
    rec = np.asarray(recorded, dtype=np.float64)
    if ref.ndim > 1:
        ref = np.mean(ref, axis=1)
    if rec.ndim > 1:
        rec = np.mean(rec, axis=1)

    # limit size for correlation
    max_lag = int(max_lag_seconds * samplerate)
    # use FFT-based correlation for speed
    n = 1 << ((len(ref) + len(rec) - 1) - 1).bit_length()
    # zero-pad
    R = np.fft.rfft(ref, n=n)
    S = np.fft.rfft(rec, n=n)
    corr = np.fft.irfft(R * np.conj(S), n=n)
    # shift to center
    corr = np.concatenate([corr[-max_lag:], corr[: max_lag + 1]])
    lag_idx = np.argmax(np.abs(corr)) - max_lag
    delay_samples = -lag_idx  # sign convention: positive means rec lags
    delay_seconds = delay_samples / float(samplerate)
    return delay_seconds, int(delay_samples)
