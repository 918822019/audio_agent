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
    """计算信号的帧级 RMS（Root Mean Square）序列。

    将输入信号分帧并计算每帧的 RMS 值，用于分析信号能量的时变特性。
    对于多通道信号，先平均为单声道再处理。

    Args:
        signal: 输入信号数组，支持 1-D（单声道）或 2-D（多通道）。
        frame_size: 帧长度，单位为样本数，默认 2048。决定时间分辨率。
        hop: 帧移步长，单位为样本数，默认 1024。控制帧之间的重叠程度。

    Returns:
        一维 numpy 数组，包含每帧的 RMS 值。当信号长度小于帧长度时返回单元素数组。

    Note:
        帧间重叠率为 (frame_size - hop) / frame_size，默认约 50% 重叠。
    """
    # 转换为 float64 精度以保证计算准确性
    x = np.asarray(signal, dtype=np.float64)
    # 多通道信号平均为单声道
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    N = x.shape[0]
    # 信号过短时返回整体 RMS
    if N < frame_size:
        return np.array([np.sqrt(np.mean(x**2))])
    # 滑动窗口分帧计算 RMS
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
    """估计信号中的背景噪声 RMS 水平。

    基于能量统计的方法：将信号分帧后取最低能量的若干帧，认为这些帧主要包含
    背景噪声，从而估计噪声的 RMS 幅值。适用于存在静默段或低能量段的录音。

    Args:
        signal: 输入信号数组（1-D 或 2-D），若为多通道则先平均为单声道。
        frame_size: 帧长度（样本数），用于短时 RMS 计算，默认 2048。
        hop: 帧移（样本数），控制帧之间的重叠，默认 1024。
        percentile: 百分位数，用于选择最低能量帧的比例，默认 10.0。
                   例如 10 表示取所有帧中 RMS 最低的 10% 作为噪声代表。

    Returns:
        估计的噪声 RMS 值（线性幅值）。当无法计算时返回 0.0。

    Note:
        该方法假设信号中存在较低能量的帧可代表背景噪声。对于持续稳态信号
        或无静默段的录音，该估计可能偏差较大。建议在有明显静默段时使用。
    """
    # 计算所有帧的 RMS 序列
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    # 根据百分位数确定噪声阈值
    threshold = np.percentile(frms, percentile)
    # 筛选出低于阈值的低能量帧
    noise_frames = frms[frms <= threshold]
    if noise_frames.size == 0:
        # 兜底策略：使用最小帧作为噪声估计
        noise_frames = np.array([np.min(frms)])
    # 返回噪声帧的 RMS 值
    return float(np.sqrt(np.mean(noise_frames**2)))


def snr_db(signal: np.ndarray, noise: Optional[np.ndarray] = None, **kwargs) -> float:
    """计算信噪比 SNR（Signal-to-Noise Ratio），以分贝（dB）为单位。

    根据是否提供参考噪声信号，采用不同的计算策略：
    - 无噪声参考时：自动从信号中估计背景噪声（基于能量统计方法）
    - 有噪声参考且等长时：使用净信号（signal - noise）计算，精度更高
    - 有噪声参考但不等长时：直接使用噪声信号的整体 RMS 作为噪声估计

    Args:
        signal: 输入信号数组，包含期望信号与噪声的混合。
        noise: 可选的噪声参考信号。可为以下三种情况：
               - None：自动估计背景噪声
               - 与 signal 等长的数组：视为同步录制的纯噪声，使用相减方法
               - 不等长的数组：视为独立的噪声采样，直接计算其 RMS
        **kwargs: 可变参数，传递给 estimate_noise_rms 的参数，包括：
                  - frame_size (int): 帧大小，默认 2048
                  - hop (int): 帧移，默认 1024
                  - percentile (float): 百分位数，默认 10.0

    Returns:
        信噪比值（单位：dB）。计算公式：SNR = 20 * log10(signal_rms / noise_rms)
        当噪声或信号能量为 0 时返回负无穷（float("-inf")）。

    Example:
        >>> # 自动估计噪声
        >>> snr = snr_db(audio_signal)
        >>> 
        >>> # 提供独立噪声采样
        >>> snr = snr_db(mixed_signal, noise_reference)
        >>> 
        >>> # 提供同步噪声（更准确）
        >>> snr = snr_db(microphone_signal, noise_floor_recording)
    """
    # 转换为 numpy 数组并确保精度
    x = np.asarray(signal, dtype=np.float64)
    if noise is None:
        # 无噪声参考时，自动估计背景噪声
        noise_rms = estimate_noise_rms(
            signal,
            **{
                k: v
                for k, v in kwargs.items()
                if k in ("frame_size", "hop", "percentile")
            },
        )
        # 计算整体信号 RMS
        sig_rms = float(np.sqrt(np.mean(x**2)))
    else:
        # 有噪声参考时的处理
        n = np.asarray(noise, dtype=np.float64)
        # 直接使用提供的噪声信号的 RMS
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
    """估算总谐波失真 THD（Total Harmonic Distortion），以百分比表示。

    通过检测信号的基频及其谐波成分，计算谐波失真占总信号的比例。
    采用频域 + 时域混合方法：先在频域搜索基频候选，再使用时域正交投影
    精确估计各次谐波的幅值，提高测量精度。

    Args:
        signal: 输入信号数组，通常为单频正弦测试音或其录音。
        samplerate: 采样率（Hz），用于频率计算和时间轴转换。
        n_harmonics: 考虑的谐波次数上限，默认 5。即计算 2~5 次谐波的贡献。
        fmin: 基频搜索范围的下限（Hz），默认 50.0 Hz。
        fmax: 基频搜索范围的上限（Hz），默认 2000.0 Hz。

    Returns:
        THD 百分比值。例如 3.5 表示 3.5% 的总谐波失真。
        计算公式：THD = sqrt(Σ(Ak²)) / A1 × 100%，其中 A1 为基波幅值，Ak 为第 k 次谐波幅值。
        若无法确定基频或幅值为 0 则返回 NaN。

    Note:
        - 该方法对窄带正弦信号精度较高，适合音频设备失真测试
        - 对于复杂或非平稳信号，测量结果可能受窗函数和频率分辨率影响
        - 建议使用足够长的信号片段以提高频率分辨率

    Example:
        >>> # 测试 1kHz 正弦波的失真
        >>> thd = thd_percent(sine_wave, samplerate=48000, fmin=900, fmax=1100)
        >>> print(f"THD: {thd:.2f}%")
    """
    # 提高 FFT 点数以获得更高的频率分辨率，便于精确测量谐波幅值
    N = np.asarray(signal).shape[0]
    n_fft = max(4096, N * 8)
    freqs, mag = compute_spectrum(signal, samplerate, n_fft=n_fft)
    # 在指定频率范围内搜索幅值最大的频点作为基频候选
    mask = (freqs >= fmin) & (freqs <= fmax)
    if not np.any(mask):
        return float("nan")
    # 获取搜索范围内的所有频点索引
    idx_range = np.where(mask)[0]
    idx_fund_offset = int(idx_range[np.argmax(mag[idx_range])])
    fund_freq = freqs[idx_fund_offset]
    fund_mag = mag[idx_fund_offset]
    # 基频无效检查
    if fund_mag <= 0 or fund_freq <= 0:
        return float("nan")

    # 准备时域正交投影所需的时间轴
    N = np.asarray(signal).shape[0]
    t = np.arange(N) / float(samplerate)

    def amp_at(freq: float) -> float:
        """通过时域正交投影计算指定频率成分的幅值。
        
        使用最小二乘法将信号投影到该频率的正弦和余弦基函数上，
        从而精确估计该频率成分的幅值。
        
        Args:
            freq: 目标频率（Hz）
            
        Returns:
            该频率成分的幅值估计
        """
        # 构建该频率的正弦和余弦基函数
        c = np.cos(2.0 * np.pi * freq * t)
        s = np.sin(2.0 * np.pi * freq * t)
        # 因为信号可能为 sin 的线性组合，使用 2/N 因子恢复幅值
        re = 2.0 / N * float(np.sum(np.asarray(signal) * c))
        im = 2.0 / N * float(np.sum(np.asarray(signal) * s))
        return float(np.sqrt(re * re + im * im))

    # 估计基波幅值
    fund_amp = amp_at(fund_freq)
    if fund_amp <= 0:
        return float("nan")
    # 累加所有谐波的平方幅值
    harm_sum_sq = 0.0
    for k in range(2, n_harmonics + 1):
        target = fund_freq * k
        # 检查谐波频率是否超过奈奎斯特频率
        if target > samplerate / 2.0:
            break
        a = amp_at(target)
        harm_sum_sq += a * a

    # 计算 THD 百分比
    thd = (np.sqrt(harm_sum_sq) / fund_amp) * 100.0
    return float(thd)


def band_levels_db(
    signal: np.ndarray,
    samplerate: float,
    bands: Optional[List[Tuple[float, float]]] = None,
    ref: float = 1.0,
) -> Dict[str, float]:
    """返回若干频带（Hz）内的能量（以 dB 表示）。

    基于 FFT 频谱分析，计算每个频带内所有频率成分的能量总和，
    并转换为分贝值。用于快速诊断音频信号的频谱分布特性。

    Args:
        signal: 输入信号数组，支持 1-D（单声道）或 2-D（多通道）。
        samplerate: 采样率（Hz），用于频率轴计算。
        bands: 频带列表，每个元素为 (low_freq, high_freq) 元组，单位 Hz。
               默认值为 [(30,150),(150,500),(500,5000)]，分别对应：
               - 低频带：30-150Hz（低音、底鼓等）
               - 中低频带：150-500Hz（人声基频、和声等）
               - 中高频带：500-5000Hz（人声清晰度、乐器细节等）
        ref: 参考幅值，用于 dB 计算，默认 1.0。

    Returns:
        字典，键为频带名称字符串（格式："low-highHz"），值为对应的能量（dB）。
        当某频带无有效能量时返回负无穷（float("-inf")）。

    Note:
        这里使用的是幅值谱的均方近似来估计频带能量，作为快速诊断手段。
        若需严格的带通能量，请先对时域信号做带通滤波再计算时域 RMS。

    Example:
        >>> levels = band_levels_db(audio_signal, samplerate=48000)
        >>> print(levels)
        {'30-150Hz': -12.5, '150-500Hz': -8.3, '500-5000Hz': -15.2}
    """
    # 使用默认频带设置
    if bands is None:
        bands = [(30.0, 150.0), (150.0, 500.0), (500.0, 5000.0)]
    # 计算信号的幅度谱
    freqs, mag = compute_spectrum(signal, samplerate)
    out: Dict[str, float] = {}
    # mag 是幅值谱；我们以带内均方值近似能量
    # 遍历所有频带并计算每个频带的能量
    for low, high in bands:
        # 创建频带掩码，筛选出该频带内的频率成分
        mask = (freqs >= low) & (freqs < high)
        if not np.any(mask):
            # 频带内无有效频率成分
            out[f"{int(low)}-{int(high)}Hz"] = float("-inf")
            continue
        # 提取该频带内的幅度谱数据
        band_mag = mag[mask]
        # RMS of band (基于幅值谱的近似)
        band_rms = float(np.sqrt(np.mean(band_mag**2)))
        if band_rms <= 0:
            # 频带能量为零或负
            out[f"{int(low)}-{int(high)}Hz"] = float("-inf")
        else:
            # 转换为分贝值并存储结果
            out[f"{int(low)}-{int(high)}Hz"] = 20.0 * np.log10(band_rms / ref)
    return out


__all__ = ["snr_db", "thd_percent", "band_levels_db", "estimate_noise_rms"]


def yin_f0(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 512,
    fmin: float = 50.0,
    fmax: float = 500.0,
    threshold: float = 0.1,
) -> Tuple[np.ndarray, np.ndarray]:
    """使用 YIN 算法估计每帧基频 (F0)。

    返回 (times, f0s)。不可决定时 f0=0。实现为帧级 YIN 的简化版本，适用于说话/人声基频检测。
    """
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    N = x.shape[0]
    if N < frame_size:
        return np.array([0.0]), np.array([0.0])

    def difference_function(frame: np.ndarray, n_maxlag: int) -> np.ndarray:
        df = np.zeros(n_maxlag + 1, dtype=np.float64)
        for tau in range(1, n_maxlag + 1):
            diff = frame[:-tau] - frame[tau:]
            df[tau] = np.sum(diff * diff)
        return df

    def cumulative_mean_normalized_difference(df: np.ndarray) -> np.ndarray:
        cmnd = np.zeros_like(df)
        cmnd[0] = 1.0
        running_sum = 0.0
        for tau in range(1, len(df)):
            running_sum += df[tau]
            cmnd[tau] = df[tau] * tau / running_sum if running_sum > 0 else 1.0
        return cmnd

    times = []
    f0s = []
    n_maxlag = int(samplerate / fmin)
    n_minlag = max(1, int(samplerate / fmax))
    for i in range(0, N - frame_size + 1, hop):
        frame = x[i : i + frame_size] * np.hanning(frame_size)
        df = difference_function(frame, n_maxlag)
        cmnd = cumulative_mean_normalized_difference(df)
        # search for first dip below threshold
        candidates = np.where(cmnd[n_minlag:] < threshold)[0]
        if candidates.size == 0:
            f0 = 0.0
        else:
            tau = candidates[0] + n_minlag
            # parabolic interpolation
            if 1 <= tau < len(cmnd) - 1:
                a = cmnd[tau - 1]
                b = cmnd[tau]
                c = cmnd[tau + 1]
                denom = a + c - 2 * b
                if denom != 0:
                    tau = tau + (a - c) / (2 * denom)
            f0 = samplerate / float(tau) if tau > 0 else 0.0
        times.append((i + frame_size / 2) / samplerate)
        f0s.append(f0)

    return np.array(times), np.array(f0s)


def f0_stats(f0s: np.ndarray) -> Dict[str, float]:
    """返回基频序列的简单统计：mean, median, valid_ratio（非零比例）。"""
    f = np.asarray(f0s, dtype=np.float64)
    valid = f > 0
    if not np.any(valid):
        return {"mean": 0.0, "median": 0.0, "valid_ratio": 0.0}
    vals = f[valid]
    return {
        "mean": float(np.mean(vals)),
        "median": float(np.median(vals)),
        "valid_ratio": float(np.mean(valid)),
    }


def voice_activity_ratio(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    percentile: float = 30.0,
) -> float:
    """估计话音比：讲话时间 / 总时长（以帧为单位）。

    使用基于短时 RMS 的简单 VAD：将 RMS 大于指定 percentile 的帧视为有声。
    返回值介于 0-1 之间。
    """
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    thresh = np.percentile(frms, percentile)
    voiced = frms > thresh
    return float(np.mean(voiced))


def wpm_from_transcript(transcript: str, duration_seconds: float) -> float:
    """根据文字转录计算 WPM（每分钟单词数）。

    要求传入完整 transcript（空格分词）和音频时长（秒）。
    """
    if duration_seconds <= 0:
        return 0.0
    words = len(transcript.split())
    return float(words / (duration_seconds / 60.0))


def wpm_estimate(
    signal: np.ndarray,
    samplerate: float,
    transcript: Optional[str] = None,
    avg_wps: float = 2.0,
) -> float:
    """估算 WPM：优先使用 `transcript`，否则基于话音时间与平均词速 `avg_wps` 估计。

    `avg_wps` 是平均词/秒，默认 2.0 对应约 120 WPM。
    """
    duration = float(np.asarray(signal).shape[0]) / float(samplerate)
    if duration <= 0:
        return 0.0
    if transcript is not None:
        return wpm_from_transcript(transcript, duration)
    # 使用 VAD 估计讲话时长
    vad_ratio = voice_activity_ratio(signal)
    speech_time = vad_ratio * duration
    est_words = speech_time * avg_wps
    return float(est_words / (duration / 60.0))


def pitch_change_rate(f0s: np.ndarray, hop_seconds: float) -> float:
    """计算基频变化率（Hz/秒）：基于有效 f0 序列的平均绝对差分除以帧间隔。

    忽略 f0==0 的无声帧。
    """
    f = np.asarray(f0s, dtype=np.float64)
    valid = f > 0
    if np.sum(valid) < 2:
        return 0.0
    vf = f[valid]
    diffs = np.abs(np.diff(vf))
    mean_diff_per_frame = np.mean(diffs)
    return float(mean_diff_per_frame / hop_seconds)


# 将新函数加入导出
__all__.extend(
    [
        "yin_f0",
        "f0_stats",
        "voice_activity_ratio",
        "wpm_from_transcript",
        "wpm_estimate",
        "pitch_change_rate",
    ]
)
