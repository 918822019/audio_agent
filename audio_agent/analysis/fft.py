"""FFT / 频谱分析工具。

提供简单的单声道频谱计算工具 `compute_spectrum`，返回一侧频谱（非负频率）和对应幅值。

注意与实现细节：
- 输入信号会在时域上乘以 Hanning 窗以减少泄漏。
- 返回的 `magnitude` 是经过窗函数归一化后的线性幅值。对于功率或 dB 计算，可使用 `20*log10(mag)` 或 `10*log10(mag**2)`。

示例:
    freqs, mag = compute_spectrum(signal, samplerate)
    mag_db = 20.0 * np.log10(np.maximum(mag, 1e-20))
"""

from typing import Tuple, Optional
import numpy as np

# 音频文件读取工具
try:
    import soundfile as sf
except ImportError:
    sf = None


def compute_spectrum(
    signal: np.ndarray, samplerate: float, n_fft: Optional[int] = None
) -> Tuple[np.ndarray, np.ndarray]:
    """Compute one-sided frequency and magnitude spectrum for a mono signal.

    Args:
        signal: 1-D numpy array of samples (float). Multi通道信号将被混合为单声道（平均）。
        samplerate: 采样率（Hz）。
        n_fft: FFT 长度。若为 `None`，使用大于等于信号长度的最小 2 的幂值。

    Returns:
        freqs: 频率轴（Hz），长度为 `n_fft//2+1`。
        magnitude: 对应每个频点的线性幅值（已考虑窗函数增益校正）。

    实现细节：对输入乘以 Hanning 窗并使用 `np.fft.rfft` 计算单边谱，幅值通过窗函数能量做了近似归一化。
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


def process_audio_file(path: str):
    """
    读取音频文件（wav/mp3/flac），返回单声道 numpy array 和采样率。
    """
    if sf is None:
        raise ImportError("soundfile 库未安装，请 pip install soundfile")
    data, samplerate = sf.read(path)
    if data.ndim > 1:
        # 多通道混为单声道
        data = np.mean(data, axis=1)
    return data, samplerate
