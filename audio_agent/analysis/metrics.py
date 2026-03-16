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


def _to_mono_float64(signal: np.ndarray) -> np.ndarray:
    """将输入信号转换为 float64 单声道。"""
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim > 1:
        x = np.mean(x, axis=1)
    return x


def _to_stereo_float64(signal: np.ndarray) -> np.ndarray:
    """将输入转换为 shape=(N, C) 的 float64，多通道不足2时复制。"""
    x = np.asarray(signal, dtype=np.float64)
    if x.ndim == 1:
        x = np.stack([x, x], axis=1)
    elif x.ndim == 2 and x.shape[1] == 1:
        x = np.repeat(x, 2, axis=1)
    return x


def _frame_rms(
    signal: np.ndarray, frame_size: int = 2048, hop: int = 1024
) -> np.ndarray:
    """计算信号的帧级 RMS（Root Mean Square）序列。"""
    x = _to_mono_float64(signal)
    N = x.shape[0]
    if N < frame_size:
        return np.array([np.sqrt(np.mean(x**2))])
    frames = []
    for i in range(0, N - frame_size + 1, hop):
        f = x[i : i + frame_size]
        frames.append(np.sqrt(np.mean(f * f)))
    return np.array(frames)


def _frame_signal(
    signal: np.ndarray, frame_size: int = 2048, hop: int = 1024
) -> np.ndarray:
    """将信号按帧切分为 shape=(n_frames, frame_size) 的数组。"""
    x = _to_mono_float64(signal)
    N = x.shape[0]
    if N < frame_size:
        pad = np.zeros(frame_size, dtype=np.float64)
        pad[:N] = x
        return pad[None, :]
    frames = []
    for i in range(0, N - frame_size + 1, hop):
        frames.append(x[i : i + frame_size])
    return np.stack(frames, axis=0)


def estimate_noise_rms(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    percentile: float = 10.0,
) -> float:
    """估计信号中的背景噪声 RMS 水平。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    threshold = np.percentile(frms, percentile)
    noise_frames = frms[frms <= threshold]
    if noise_frames.size == 0:
        noise_frames = np.array([np.min(frms)])
    return float(np.sqrt(np.mean(noise_frames**2)))


def snr_db(signal: np.ndarray, noise: Optional[np.ndarray] = None, **kwargs) -> float:
    """计算信噪比 SNR（dB）。"""
    x = _to_mono_float64(signal)
    if noise is None:
        noise_rms = estimate_noise_rms(
            x,
            **{
                k: v
                for k, v in kwargs.items()
                if k in ("frame_size", "hop", "percentile")
            },
        )
        sig_rms = float(np.sqrt(np.mean(x**2)))
    else:
        n = _to_mono_float64(noise)
        noise_rms = float(np.sqrt(np.mean(n**2)))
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
    """估算总谐波失真 THD（%）。"""
    x = _to_mono_float64(signal)
    N = x.shape[0]
    n_fft = max(4096, N * 8)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    mask = (freqs >= fmin) & (freqs <= fmax)
    if not np.any(mask):
        return float("nan")
    idx_range = np.where(mask)[0]
    idx_fund_offset = int(idx_range[np.argmax(mag[idx_range])])
    fund_freq = freqs[idx_fund_offset]
    fund_mag = mag[idx_fund_offset]
    if fund_mag <= 0 or fund_freq <= 0:
        return float("nan")

    t = np.arange(N) / float(samplerate)

    def amp_at(freq: float) -> float:
        c = np.cos(2.0 * np.pi * freq * t)
        s = np.sin(2.0 * np.pi * freq * t)
        re = 2.0 / N * float(np.sum(x * c))
        im = 2.0 / N * float(np.sum(x * s))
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
    """返回若干频带（Hz）内的能量（dB）。"""
    if bands is None:
        bands = [(30.0, 150.0), (150.0, 500.0), (500.0, 5000.0)]
    freqs, mag = compute_spectrum(signal, samplerate)
    out: Dict[str, float] = {}
    for low, high in bands:
        mask = (freqs >= low) & (freqs < high)
        if not np.any(mask):
            out[f"{int(low)}-{int(high)}Hz"] = float("-inf")
            continue
        band_mag = mag[mask]
        band_rms = float(np.sqrt(np.mean(band_mag**2)))
        if band_rms <= 0:
            out[f"{int(low)}-{int(high)}Hz"] = float("-inf")
        else:
            out[f"{int(low)}-{int(high)}Hz"] = 20.0 * np.log10(band_rms / ref)
    return out


def frequency_response_deviation_db(
    signal: np.ndarray,
    samplerate: float,
    target_slope_db_per_octave: float = 0.0,
    fmin: float = 20.0,
    fmax: Optional[float] = None,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """频响偏离（相对目标斜率）统计。"""
    x = _to_mono_float64(signal)
    if fmax is None:
        fmax = samplerate / 2.0
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    mask = (freqs >= fmin) & (freqs <= fmax)
    if not np.any(mask):
        return {
            "fr_dev_db_mean": 0.0,
            "fr_dev_db_p95": 0.0,
            "fr_dev_db_max": 0.0,
        }
    f = freqs[mask]
    m = 20.0 * np.log10(np.maximum(mag[mask], 1e-20))
    # 目标曲线：以 fmin 为参考的线性 octave 斜率
    target = target_slope_db_per_octave * np.log2(np.maximum(f, 1e-20) / fmin)
    dev = m - target
    # 去掉整体增益偏移，只看“形状偏差”
    dev = dev - np.mean(dev)
    adev = np.abs(dev)
    return {
        "fr_dev_db_mean": float(np.mean(adev)),
        "fr_dev_db_p95": float(np.percentile(adev, 95)),
        "fr_dev_db_max": float(np.max(adev)),
    }


def stereo_consistency(
    signal: np.ndarray,
    samplerate: float,
    max_lag_ms: float = 2.0,
) -> Dict[str, float]:
    """左右声道一致性：电平差、相关性、相对延迟。"""
    x = _to_stereo_float64(signal)
    left = x[:, 0]
    right = x[:, 1]
    l_rms = np.sqrt(np.mean(left**2)) + 1e-20
    r_rms = np.sqrt(np.mean(right**2)) + 1e-20
    lr_level_diff_db = float(20.0 * np.log10(l_rms / r_rms))

    if np.std(left) <= 1e-20 or np.std(right) <= 1e-20:
        lr_corr = 0.0
    else:
        lr_corr = float(np.corrcoef(left, right)[0, 1])

    max_lag = int(max_lag_ms * 1e-3 * samplerate)
    max_lag = max(1, max_lag)
    n = 1 << ((len(left) + len(right) - 1) - 1).bit_length()
    R = np.fft.rfft(left, n=n)
    S = np.fft.rfft(right, n=n)
    corr = np.fft.irfft(R * np.conj(S), n=n)
    corr = np.concatenate([corr[-max_lag:], corr[: max_lag + 1]])
    lag = int(np.argmax(np.abs(corr)) - max_lag)
    return {
        "lr_level_diff_db": lr_level_diff_db,
        "lr_corr": lr_corr,
        "lr_delay_samples": float(lag),
        "lr_delay_ms": float(lag / samplerate * 1000.0),
    }


def hum_components_db(
    signal: np.ndarray,
    samplerate: float,
    mains_freq: float = 50.0,
    n_harmonics: int = 6,
    bandwidth_hz: float = 1.0,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """工频嗡声分量（基波及谐波）幅值 dBFS 与总量。"""
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    out: Dict[str, float] = {}
    powers = []
    for k in range(1, n_harmonics + 1):
        f0 = mains_freq * k
        if f0 >= samplerate / 2.0:
            break
        mask = (freqs >= (f0 - bandwidth_hz)) & (freqs <= (f0 + bandwidth_hz))
        if not np.any(mask):
            amp = 0.0
        else:
            amp = float(np.sqrt(np.mean(mag[mask] ** 2)))
        out[f"hum_{int(round(f0))}hz_db"] = float(20.0 * np.log10(max(amp, 1e-20)))
        powers.append(amp * amp)
    hum_total = float(np.sqrt(np.sum(powers))) if powers else 0.0
    out["hum_total_db"] = float(20.0 * np.log10(max(hum_total, 1e-20)))
    return out


def noise_floor_dbfs(
    signal: np.ndarray,
    frame_size: int = 4096,
    hop: int = 2048,
    percentile: float = 10.0,
) -> Dict[str, float]:
    """噪声底（dBFS）与 A 加权近似噪声底（dBFS）。"""
    x = _to_mono_float64(signal)
    nrms = estimate_noise_rms(x, frame_size=frame_size, hop=hop, percentile=percentile)
    base_db = float(20.0 * np.log10(max(nrms, 1e-20)))

    # A-weight 近似：简化高通 + 高频提升（工程近似）
    # y[n] = x[n] - x[n-1] （高通）后再做轻微一阶 pre-emphasis
    y = np.empty_like(x)
    if x.size == 0:
        y = x
    else:
        y[0] = x[0]
        y[1:] = x[1:] - x[:-1]
        y[1:] = y[1:] - 0.95 * y[:-1]
    nrms_a = estimate_noise_rms(y, frame_size=frame_size, hop=hop, percentile=percentile)
    a_db = float(20.0 * np.log10(max(nrms_a, 1e-20)))

    return {
        "noise_floor_dbfs": base_db,
        "noise_floor_a_weighted_dbfs": a_db,
    }


def clipping_events(
    signal: np.ndarray,
    clip_threshold: float = 0.999,
    min_event_len: int = 2,
    samplerate: Optional[float] = None,
) -> Dict[str, float]:
    """削波事件统计（连续超阈值段）。"""
    x = _to_mono_float64(signal)
    if x.size == 0:
        return {"clip_event_count": 0.0, "clip_event_rate_per_s": 0.0}
    mask = np.abs(x) >= clip_threshold
    count = 0
    run = 0
    for m in mask:
        if m:
            run += 1
        else:
            if run >= min_event_len:
                count += 1
            run = 0
    if run >= min_event_len:
        count += 1
    if samplerate is not None and samplerate > 0:
        rate = float(count / (x.size / samplerate))
    else:
        rate = 0.0
    return {"clip_event_count": float(count), "clip_event_rate_per_s": rate}


def zero_crossing_rate(
    signal: np.ndarray, frame_size: int = 2048, hop: int = 1024
) -> Dict[str, float]:
    """计算过零率（ZCR）统计特征。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    zcr_vals = []
    for f in frames:
        s = np.sign(f)
        s[s == 0] = 1
        z = np.mean(s[:-1] != s[1:]) if f.size > 1 else 0.0
        zcr_vals.append(float(z))
    arr = np.asarray(zcr_vals, dtype=np.float64)
    return {
        "zcr_mean": float(np.mean(arr)),
        "zcr_std": float(np.std(arr)),
        "zcr_median": float(np.median(arr)),
    }


def spectral_shape_features(
    signal: np.ndarray,
    samplerate: float,
    rolloff_percent: float = 0.85,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """计算谱形状特征：质心、带宽、滚降、平坦度。"""
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    eps = 1e-20
    m = np.maximum(mag, eps)
    power = m * m
    p_sum = float(np.sum(power))
    if p_sum <= 0:
        return {
            "spectral_centroid_hz": 0.0,
            "spectral_bandwidth_hz": 0.0,
            "spectral_rolloff_hz": 0.0,
            "spectral_flatness": 0.0,
        }

    centroid = float(np.sum(freqs * power) / p_sum)
    bandwidth = float(np.sqrt(np.sum(((freqs - centroid) ** 2) * power) / p_sum))
    csum = np.cumsum(power)
    target = rolloff_percent * csum[-1]
    idx = int(np.searchsorted(csum, target))
    idx = min(max(idx, 0), len(freqs) - 1)
    rolloff = float(freqs[idx])

    gmean = float(np.exp(np.mean(np.log(m))))
    amean = float(np.mean(m))
    flatness = float(gmean / amean) if amean > 0 else 0.0

    return {
        "spectral_centroid_hz": centroid,
        "spectral_bandwidth_hz": bandwidth,
        "spectral_rolloff_hz": rolloff,
        "spectral_flatness": flatness,
    }


def spectral_flux(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 1024,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """谱流量：相邻帧归一化谱差异（越大表示时变越剧烈）。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    if frames.shape[0] < 2:
        return {"spectral_flux_mean": 0.0, "spectral_flux_std": 0.0}
    if n_fft is None:
        n_fft = frame_size
    prev = None
    vals = []
    w = np.hanning(frame_size)
    for f in frames:
        X = np.fft.rfft(f * w, n=n_fft)
        m = np.abs(X)
        denom = np.linalg.norm(m) + 1e-20
        m = m / denom
        if prev is not None:
            vals.append(float(np.sqrt(np.sum((m - prev) ** 2))))
        prev = m
    arr = np.asarray(vals, dtype=np.float64)
    return {"spectral_flux_mean": float(np.mean(arr)), "spectral_flux_std": float(np.std(arr))}


def harmonic_ratio(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 1024,
    fmin: float = 50.0,
    fmax: float = 500.0,
) -> Dict[str, float]:
    """谐波比（近似 HNR）：基于自相关峰值与零延迟能量比。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    min_lag = max(1, int(samplerate / fmax))
    max_lag = max(min_lag + 1, int(samplerate / fmin))
    ratios = []
    for f in frames:
        f0 = f - np.mean(f)
        ac = np.correlate(f0, f0, mode="full")
        ac = ac[len(ac) // 2 :]
        if ac[0] <= 1e-20:
            ratios.append(0.0)
            continue
        end = min(max_lag + 1, ac.size)
        if min_lag >= end:
            ratios.append(0.0)
            continue
        peak = float(np.max(ac[min_lag:end]))
        ratios.append(max(0.0, peak / float(ac[0])))
    arr = np.asarray(ratios, dtype=np.float64)
    mean_ratio = float(np.mean(arr)) if arr.size > 0 else 0.0
    hnr_db = float(10.0 * np.log10(mean_ratio / max(1e-20, 1.0 - mean_ratio))) if 0.0 < mean_ratio < 1.0 else (100.0 if mean_ratio >= 1.0 else -100.0)
    return {"harmonic_ratio_mean": mean_ratio, "hnr_db_approx": hnr_db}


def autocorr_pitch_confidence(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 1024,
    fmin: float = 50.0,
    fmax: float = 500.0,
) -> Dict[str, float]:
    """自相关基频置信度：候选峰值归一化强度统计。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    min_lag = max(1, int(samplerate / fmax))
    max_lag = max(min_lag + 1, int(samplerate / fmin))
    confs = []
    for f in frames:
        x = f - np.mean(f)
        ac = np.correlate(x, x, mode="full")
        ac = ac[len(ac) // 2 :]
        if ac[0] <= 1e-20:
            confs.append(0.0)
            continue
        end = min(max_lag + 1, ac.size)
        if min_lag >= end:
            confs.append(0.0)
            continue
        peak = float(np.max(ac[min_lag:end]))
        confs.append(max(0.0, min(1.0, peak / float(ac[0]))))
    arr = np.asarray(confs, dtype=np.float64)
    return {
        "pitch_confidence_mean": float(np.mean(arr)) if arr.size else 0.0,
        "pitch_confidence_std": float(np.std(arr)) if arr.size else 0.0,
    }


def clipping_ratio(signal: np.ndarray, clip_threshold: float = 0.999) -> float:
    """削波占比：|x| >= clip_threshold 的样本比例。"""
    x = _to_mono_float64(signal)
    if x.size == 0:
        return 0.0
    return float(np.mean(np.abs(x) >= clip_threshold))


def dc_offset(signal: np.ndarray) -> float:
    """直流偏置（均值）。"""
    x = _to_mono_float64(signal)
    if x.size == 0:
        return 0.0
    return float(np.mean(x))


def envelope_attack_release(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 1024,
    hop: int = 256,
) -> Dict[str, float]:
    """包络攻击/释放速度统计（线性幅值每秒变化）。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    env = np.mean(np.abs(frames), axis=1)
    if env.size < 2:
        return {"attack_rate_mean": 0.0, "release_rate_mean": 0.0}
    d = np.diff(env) / (hop / float(samplerate))
    attack = d[d > 0]
    release = -d[d < 0]
    return {
        "attack_rate_mean": float(np.mean(attack)) if attack.size else 0.0,
        "release_rate_mean": float(np.mean(release)) if release.size else 0.0,
    }


def dynamic_range_percentile_db(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    p_low: float = 5.0,
    p_high: float = 95.0,
    ref: float = 1.0,
) -> float:
    """分位动态范围：P_high - P_low（基于帧级 RMS dB）。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    eps = 1e-20
    db = 20.0 * np.log10(np.maximum(frms, eps) / max(ref, eps))
    return float(np.percentile(db, p_high) - np.percentile(db, p_low))


def spectral_contrast(
    signal: np.ndarray,
    samplerate: float,
    n_bands: int = 6,
    fmin: float = 50.0,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """简化谱对比度：各子带内 P90-P10（dB）并做均值统计。"""
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    eps = 1e-20
    mag_db = 20.0 * np.log10(np.maximum(mag, eps))
    nyq = samplerate / 2.0
    edges = np.geomspace(max(fmin, 1.0), nyq, num=n_bands + 1)
    vals = []
    for i in range(n_bands):
        lo, hi = edges[i], edges[i + 1]
        m = (freqs >= lo) & (freqs < hi)
        if not np.any(m):
            continue
        b = mag_db[m]
        vals.append(float(np.percentile(b, 90) - np.percentile(b, 10)))
    arr = np.asarray(vals, dtype=np.float64)
    return {
        "spectral_contrast_mean_db": float(np.mean(arr)) if arr.size else 0.0,
        "spectral_contrast_std_db": float(np.std(arr)) if arr.size else 0.0,
    }


def crest_factor_db(signal: np.ndarray, eps: float = 1e-20) -> float:
    """计算峰值因子（dB）：20*log10(peak/rms)。"""
    x = _to_mono_float64(signal)
    peak = float(np.max(np.abs(x))) if x.size > 0 else 0.0
    rms = float(np.sqrt(np.mean(x**2))) if x.size > 0 else 0.0
    if peak <= eps or rms <= eps:
        return 0.0
    return float(20.0 * np.log10(peak / rms))


def short_time_energy_stats(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
) -> Dict[str, float]:
    """短时能量统计：均值/标准差/中位数/分位数。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    energy = frms**2
    return {
        "ste_mean": float(np.mean(energy)),
        "ste_std": float(np.std(energy)),
        "ste_median": float(np.median(energy)),
        "ste_p10": float(np.percentile(energy, 10)),
        "ste_p90": float(np.percentile(energy, 90)),
    }


def silence_ratio(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    threshold_db: float = -45.0,
    ref: float = 1.0,
) -> float:
    """静音占比：低于阈值（dBFS）的帧比例。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    eps = 1e-20
    db = 20.0 * np.log10(np.maximum(frms, eps) / max(ref, eps))
    return float(np.mean(db < threshold_db))


def rms_fluctuation_db(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    ref: float = 1.0,
) -> float:
    """RMS 波动（dB 标准差）：反映时变动态起伏。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    vals = np.array([rms_db(f, ref=ref) for f in frames], dtype=np.float64)
    finite = np.isfinite(vals)
    if not np.any(finite):
        return 0.0
    return float(np.std(vals[finite]))


def extract_features(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 1024,
    noise_percentile: float = 10.0,
    silence_threshold_db: float = -45.0,
    rolloff_percent: float = 0.85,
    ref: float = 1.0,
) -> Dict[str, float]:
    """统一提取常用分析特征，返回扁平字典。"""
    x = _to_mono_float64(signal)
    feats: Dict[str, float] = {}

    feats["rms_db"] = float(rms_db(x, ref=ref))
    feats["crest_factor_db"] = float(crest_factor_db(x))
    feats["clipping_ratio"] = float(clipping_ratio(x))
    feats["dc_offset"] = float(dc_offset(x))

    noise_rms = estimate_noise_rms(
        x, frame_size=frame_size, hop=hop, percentile=noise_percentile
    )
    feats["noise_rms_est"] = float(noise_rms)
    feats["snr_db_est"] = float(
        snr_db(
            x,
            noise=None,
            frame_size=frame_size,
            hop=hop,
            percentile=noise_percentile,
        )
    )

    feats.update(zero_crossing_rate(x, frame_size=frame_size, hop=hop))
    feats.update(short_time_energy_stats(x, frame_size=frame_size, hop=hop))
    feats["silence_ratio"] = float(
        silence_ratio(
            x,
            frame_size=frame_size,
            hop=hop,
            threshold_db=silence_threshold_db,
            ref=ref,
        )
    )
    feats["rms_fluctuation_db"] = float(
        rms_fluctuation_db(x, frame_size=frame_size, hop=hop, ref=ref)
    )
    feats["dynamic_range_p95_p5_db"] = float(
        dynamic_range_percentile_db(
            x, frame_size=frame_size, hop=hop, p_low=5.0, p_high=95.0, ref=ref
        )
    )

    feats.update(
        spectral_shape_features(
            x,
            samplerate=samplerate,
            rolloff_percent=rolloff_percent,
        )
    )
    feats.update(
        spectral_flux(
            x,
            samplerate=samplerate,
            frame_size=frame_size,
            hop=hop,
        )
    )
    feats.update(
        harmonic_ratio(
            x,
            samplerate=samplerate,
            frame_size=frame_size,
            hop=hop,
        )
    )
    feats.update(
        autocorr_pitch_confidence(
            x,
            samplerate=samplerate,
            frame_size=frame_size,
            hop=hop,
        )
    )
    feats.update(
        envelope_attack_release(
            x,
            samplerate=samplerate,
            frame_size=min(frame_size, 1024),
            hop=min(hop, 256),
        )
    )
    feats.update(
        spectral_contrast(
            x,
            samplerate=samplerate,
        )
    )

    # 声卡调校增强特征
    feats.update(
        frequency_response_deviation_db(
            x,
            samplerate=samplerate,
            target_slope_db_per_octave=0.0,
        )
    )
    feats.update(
        hum_components_db(
            x,
            samplerate=samplerate,
            mains_freq=50.0,
            n_harmonics=6,
            bandwidth_hz=1.0,
        )
    )
    feats.update(
        noise_floor_dbfs(
            x,
            frame_size=max(frame_size, 4096),
            hop=max(hop, 2048),
            percentile=noise_percentile,
        )
    )
    feats.update(
        clipping_events(
            x,
            clip_threshold=0.999,
            min_event_len=2,
            samplerate=samplerate,
        )
    )

    # 立体声一致性（若输入是单声道，也会按双通道复制后返回中性结果）
    feats.update(
        stereo_consistency(
            signal,
            samplerate=samplerate,
            max_lag_ms=2.0,
        )
    )

    levels = band_levels_db(x, samplerate=samplerate)
    for k, v in levels.items():
        feats[f"band_{k}"] = float(v)

    return feats


__all__ = [
    "snr_db",
    "thd_percent",
    "band_levels_db",
    "estimate_noise_rms",
    "frequency_response_deviation_db",
    "stereo_consistency",
    "hum_components_db",
    "noise_floor_dbfs",
    "clipping_events",
    "zero_crossing_rate",
    "spectral_shape_features",
    "spectral_flux",
    "harmonic_ratio",
    "autocorr_pitch_confidence",
    "clipping_ratio",
    "dc_offset",
    "envelope_attack_release",
    "dynamic_range_percentile_db",
    "spectral_contrast",
    "crest_factor_db",
    "short_time_energy_stats",
    "silence_ratio",
    "rms_fluctuation_db",
    "extract_features",
]


def yin_f0(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 512,
    fmin: float = 50.0,
    fmax: float = 500.0,
    threshold: float = 0.1,
) -> Tuple[np.ndarray, np.ndarray]:
    """使用 YIN 算法估计每帧基频 (F0)。"""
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
        candidates = np.where(cmnd[n_minlag:] < threshold)[0]
        if candidates.size == 0:
            f0 = 0.0
        else:
            tau = candidates[0] + n_minlag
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
    """返回基频序列统计。"""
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
    """估计话音比。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    thresh = np.percentile(frms, percentile)
    voiced = frms > thresh
    return float(np.mean(voiced))


def wpm_from_transcript(transcript: str, duration_seconds: float) -> float:
    """根据转录计算 WPM。"""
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
    """估算 WPM。"""
    duration = float(np.asarray(signal).shape[0]) / float(samplerate)
    if duration <= 0:
        return 0.0
    if transcript is not None:
        return wpm_from_transcript(transcript, duration)
    vad_ratio = voice_activity_ratio(signal)
    speech_time = vad_ratio * duration
    est_words = speech_time * avg_wps
    return float(est_words / (duration / 60.0))


def pitch_change_rate(f0s: np.ndarray, hop_seconds: float) -> float:
    """计算基频变化率（Hz/s）。"""
    f = np.asarray(f0s, dtype=np.float64)
    valid = f > 0
    if np.sum(valid) < 2:
        return 0.0
    vf = f[valid]
    diffs = np.abs(np.diff(vf))
    mean_diff_per_frame = np.mean(diffs)
    return float(mean_diff_per_frame / hop_seconds)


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
