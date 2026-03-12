"""常用信号指标计算：SNR、THD、频率响应带能量等。

本模块提供直播/录音场景中实用的信号质量估计函数：
- `snr_db`: 基于 RMS 的信噪比估计（支持传入噪声或自动估计背景噪声）。
- `thd_percent`: 总谐波失真（THD %），对含基频的信号使用时域投影估计谐波幅值以提高精度。
- `band_levels_db`: 计算指定频带的幅值能量并以 dB 报告，便于快速诊断频谱不平衡。

注意：这些方法为工程估计，针对实时/批量场景做了权衡，若需符合工业测量标准（如 IEC）请使用专门测量流程。
"""

from typing import List, Tuple, Dict, Optional
import numpy as np

from .fft import compute_spectrum
from .dynamics import rms_db


def _frame_rms(
    signal: np.ndarray, frame_size: int = 2048, hop: int = 1024
) -> np.ndarray:
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    N = x.shape[0]
    if N < frame_size:
        return np.array([np.sqrt(np.mean(x**2))])
    frames = []
    for i in range(0, N - frame_size + 1, hop):
        f = x[i : i + frame_size]
        frames.append(np.sqrt(np.mean(f * f)))
    return np.array(frames)


def estimate_noise_rms(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    percentile: float = 10.0,
) -> float:
    """估计信号中的噪声 RMS：取若干帧中 RMS 最低的 `percentile` 百分比并返回其均值 RMS。

    Args:
        signal: 输入信号（1-D 或 2-D，若为多通道则先平均为单声道）。
        frame_size: 帧长度（样本数），用于短时 RMS 计算。
        hop: 帧移（样本数）。
        percentile: 选择最低能量帧的百分比（例如 10 表示取最低 10% 的帧）。

    Returns:
        估计的噪声 RMS（线性幅值）。当无法计算时返回 0.0。

    说明：该方法假设信号中存在较低能量的帧可代表背景噪声；对于持续稳态信号或无静默段的录音，该估计可能偏差较大。
    """
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    threshold = np.percentile(frms, percentile)
    noise_frames = frms[frms <= threshold]
    if noise_frames.size == 0:
        # 兜底：使用最小帧
        noise_frames = np.array([np.min(frms)])
    return float(np.sqrt(np.mean(noise_frames**2)))


def snr_db(signal: np.ndarray, noise: Optional[np.ndarray] = None, **kwargs) -> float:
    """计算信噪比（dB）。

    行为：
    - 若 `noise` 为 None，则通过 `estimate_noise_rms` 在时间上估计背景噪声 RMS；
    - 若提供 `noise` 且其与 `signal` 长度相同，则使用 `signal - noise` 作为净信号估计信号 RMS（更准确）；
    - 若提供 `noise` 但长度不匹配，则使用提供的 `noise` 的整体 RMS 作为噪声估计。

    返回值：SNR（dB），当噪声或信号能量为 0 时返回 `-inf`。
    """
    x = np.asarray(signal, dtype=np.float64)
    if noise is None:
        noise_rms = estimate_noise_rms(
            signal,
            **{
                k: v
                for k, v in kwargs.items()
                if k in ("frame_size", "hop", "percentile")
            },
        )
        sig_rms = float(np.sqrt(np.mean(x**2)))
    else:
        n = np.asarray(noise, dtype=np.float64)
        noise_rms = float(np.sqrt(np.mean(n**2)))
        # 如果提供了与 signal 等长的噪声序列，使用净信号 (mix - noise) 来估计信号 RMS
        if n.shape == x.shape:
            sig_clean = x - n
            sig_rms = float(np.sqrt(np.mean(sig_clean**2)))
        else:
            sig_rms = float(np.sqrt(np.mean(x**2)))
    if noise_rms <= 0 or sig_rms <= 0:
        return float("-inf")
    return 20.0 * np.log10(sig_rms / noise_rms)


def thd_percent(
    signal: np.ndarray,
    samplerate: float,
    n_harmonics: int = 5,
    fmin: float = 50.0,
    fmax: float = 2000.0,
) -> float:
    """估算总谐波失真（THD %）。

    算法要点：
    - 首先在频域（高分辨率 FFT）中确定基频候选（在 [fmin,fmax] 范围内幅值最高的频点）；
    - 若信号为窄带正弦（或其谐波组合），使用时域正交投影（对 cos/sin 基函数做内积）精确估计基频与谐波幅值；
    - 对于复杂或非平稳信号，频域方法也可工作，但需注意窗函数与频率分辨率对测量的影响。

    返回：THD 百分比（例如 3.5 表示 3.5%）。若无法确定基频或幅值为 0 则返回 NaN。
    """
    # 提高频率分辨率以便更准确地测量谐波幅值
    N = np.asarray(signal).shape[0]
    n_fft = max(4096, N * 8)
    freqs, mag = compute_spectrum(signal, samplerate, n_fft=n_fft)
    # 搜索基频索引
    mask = (freqs >= fmin) & (freqs <= fmax)
    if not np.any(mask):
        return float("nan")
    idx_range = np.where(mask)[0]
    idx_fund_offset = int(idx_range[np.argmax(mag[idx_range])])
    fund_freq = freqs[idx_fund_offset]
    fund_mag = mag[idx_fund_offset]
    if fund_mag <= 0 or fund_freq <= 0:
        return float("nan")

    # 对于合成正弦信号，使用时域正交投影（least-squares）在基频及谐波上估计幅值，精度更高
    N = np.asarray(signal).shape[0]
    t = np.arange(N) / float(samplerate)

    def amp_at(freq: float) -> float:
        c = np.cos(2.0 * np.pi * freq * t)
        s = np.sin(2.0 * np.pi * freq * t)
        # 因为信号可能为 sin 的线性组合，使用 2/N 因子恢复幅值
        re = 2.0 / N * float(np.sum(np.asarray(signal) * c))
        im = 2.0 / N * float(np.sum(np.asarray(signal) * s))
        return float(np.sqrt(re * re + im * im))

    fund_amp = amp_at(fund_freq)
    if fund_amp <= 0:
        return float("nan")
    harm_sum_sq = 0.0
    for k in range(2, n_harmonics + 1):
        target = fund_freq * k
        if target > samplerate / 2.0:
            break
        a = amp_at(target)
        harm_sum_sq += a * a

    thd = (np.sqrt(harm_sum_sq) / fund_amp) * 100.0
    return float(thd)


def band_levels_db(
    signal: np.ndarray,
    samplerate: float,
    bands: Optional[List[Tuple[float, float]]] = None,
    ref: float = 1.0,
) -> Dict[str, float]:
    """返回若干频带（Hz）内的能量（以 dB 表示）。

    默认频带：[(30,150),(150,500),(500,5000)]。

    说明：这里使用的是幅值谱的均方近似来估计频带能量，作为快速诊断手段。若需严格的带通能量，请先对时域信号做带通滤波再计算时域 RMS。
    """
    if bands is None:
        bands = [(30.0, 150.0), (150.0, 500.0), (500.0, 5000.0)]
    freqs, mag = compute_spectrum(signal, samplerate)
    out: Dict[str, float] = {}
    # mag 是幅值谱；我们以带内均方值近似能量
    for low, high in bands:
        mask = (freqs >= low) & (freqs < high)
        if not np.any(mask):
            out[f"{int(low)}-{int(high)}Hz"] = float("-inf")
            continue
        band_mag = mag[mask]
        # RMS of band (基于幅值谱的近似)
        band_rms = float(np.sqrt(np.mean(band_mag**2)))
        if band_rms <= 0:
            out[f"{int(low)}-{int(high)}Hz"] = float("-inf")
        else:
            out[f"{int(low)}-{int(high)}Hz"] = 20.0 * np.log10(band_rms / ref)
    return out


__all__ = ["snr_db", "thd_percent", "band_levels_db", "estimate_noise_rms"]
