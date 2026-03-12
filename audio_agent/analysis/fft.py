"""FFT / 频谱分析工具"""

from typing import Tuple, Optional
import numpy as np


def compute_spectrum(
    signal: np.ndarray, samplerate: float, n_fft: Optional[int] = None
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute frequency and magnitude spectrum (one-sided) for a mono signal.

    Args:
        signal: 1-D numpy array (float)
        samplerate: sample rate in Hz
        n_fft: FFT length (defaults to next power of two >= len(signal))

    Returns:
        freqs: array of frequency bins (Hz)
        magnitude: amplitude (linear) for each bin
    """
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim != 1:
        # if multi-channel, mix down
        x = np.mean(x, axis=1)

    N = x.shape[0]
    if n_fft is None:
        n_fft = 1 << (N - 1).bit_length()

    # window
    w = np.hanning(N)
    X = np.fft.rfft(x * w, n=n_fft)
    mag = np.abs(X) / (np.sum(w) / 2.0)
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / samplerate)
    return freqs, mag
