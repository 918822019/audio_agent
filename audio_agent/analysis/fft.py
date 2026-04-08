# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/fft.py
"""FFT / 频谱分析工具。

本模块提供：
1) `compute_spectrum`：对音频信号计算单边频谱（rFFT）；
2) `process_audio_file`：从音频文件读取数据并转为单声道 numpy 数组。

设计取向：
- 简洁：为分析特征提供统一底层频谱入口；
- 稳健：自动处理多通道输入；
- 工程友好：返回线性幅值，后续可自由转 dB 或功率域。

示例:
    freqs, mag = compute_spectrum(signal, samplerate)
    mag_db = 20.0 * np.log10(np.maximum(mag, 1e-20))
"""

from typing import Optional, Tuple

import numpy as np

# 可选依赖：用于读取 wav/flac/ogg 等音频文件。
# 如果环境未安装 soundfile，不影响 compute_spectrum 的使用。
try:
    import soundfile as sf
except ImportError:
    sf = None


# 函数 `compute_spectrum`：自动注释模板，需补充详细说明（Google 风格）。
def compute_spectrum(
    signal: np.ndarray, samplerate: float, n_fft: Optional[int] = None
) -> Tuple[np.ndarray, np.ndarray]:
    """计算单边频谱（频率轴 + 线性幅值）。

    Args:
        signal:
            输入音频样本。支持：
            - 1-D: shape = (N,)
            - 2-D: shape = (N, C)，会做通道平均转单声道
        samplerate:
            采样率（Hz）。
        n_fft:
            FFT 点数。若为 None，则自动取 >= N 的最小 2 的幂。

    Returns:
        (freqs, magnitude):
        - freqs: shape=(n_fft//2+1,) 的频率轴（Hz）
        - magnitude: 对应频点线性幅值（窗增益近似校正后）

    Notes:
        - 先乘 Hann 窗，降低谱泄漏；
        - 使用 rFFT，仅保留非负频率；
        - 幅值除以 (sum(window)/2) 做近似幅度归一化；
        - 若后续要计算 dB，请使用：
            20*log10(max(mag, eps))
    """
    # 统一为 float64，减少数值误差。
    x = np.asarray(signal, dtype=np.float64)

    # 多通道输入时，按通道平均混为单声道。
    if x.ndim != 1:
        x = np.mean(x, axis=1)

    # 原始样本长度。
    n_samples = x.shape[0]

    # 未指定 n_fft 时自动选择“最近的 2 的幂”，兼顾速度和分辨率。
    if n_fft is None:
        n_fft = 1 << (n_samples - 1).bit_length()

    # Hann 窗：减少频谱泄漏。
    window = np.hanning(n_samples)

    # 单边 FFT（实数输入 -> 只需非负频率）。
    spectrum = np.fft.rfft(x * window, n=n_fft)

    # 幅值谱（线性）：对窗函数增益进行近似补偿。
    magnitude = np.abs(spectrum) / (np.sum(window) / 2.0)

    # 构造频率坐标轴。
    freqs = np.fft.rfftfreq(n_fft, d=1.0 / samplerate)

    return freqs, magnitude


# 函数 `process_audio_file`：自动注释模板，需补充详细说明（Google 风格）。
def process_audio_file(path: str):
    """读取音频文件并返回单声道数据。

    Args:
        path: 音频文件路径（如 wav/flac）。

    Returns:
        (data, samplerate)
        - data: 1-D float numpy 数组（单声道）
        - samplerate: 采样率（Hz）

    Raises:
        ImportError: 未安装 soundfile 库时抛出。
    """
    if sf is None:
        raise ImportError("soundfile 库未安装，请 pip install soundfile")

    # sf.read 会返回 (samples, samplerate)
    data, samplerate = sf.read(path)

    # 若是多通道，做通道平均转单声道。
    if data.ndim > 1:
        data = np.mean(data, axis=1)

    return data, samplerate
