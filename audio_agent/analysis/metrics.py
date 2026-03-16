"""音频指标计算模块（analysis.metrics）。

设计目标：
- 提供稳健的工程化音频分析特征；
- 覆盖时域、频域、声卡调校相关（频响/工频/立体声一致性）指标；
- 保持输入友好：支持 1-D（mono）与 2-D（多通道）数组。

说明：
- 大多数函数返回 float 或 Dict[str, float]，便于直接入库或规则引擎消费；
- 默认假设满刻度 ref=1.0（dBFS 语义）；
- 对空输入、极短输入做了防御性处理，避免抛异常。
"""

from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from .dynamics import rms_db
from .fft import compute_spectrum


# -----------------------------
# 基础工具
# -----------------------------
# 通用数值下限，避免 log(0)、除零等问题。
_EPS = 1e-20


def _safe_float(x: float, default: float = 0.0) -> float:
    """将数值安全转换为有限 float。

    - 若 x 是 NaN/Inf，返回 default；
    - 否则返回 float(x)。
    """
    v = float(x)
    if not np.isfinite(v):
        return default
    return v


def _to_mono_float64(signal: np.ndarray) -> np.ndarray:
    """将输入转为 float64 单声道数组。

    处理策略：
    - 标量 -> shape=(1,)
    - 多通道 -> 对 axis=1 通道平均
    - 空输入 -> 返回长度为 1 的全零（避免后续函数崩溃）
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
    """将输入转为 shape=(N,2+) 的 float64。

    策略：
    - 标量 -> (1,1)
    - 单通道 -> 复制为双通道
    - (N,1) -> 复制列为 (N,2)
    - 空输入 -> 返回 (1,2) 全零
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
    """将信号分帧为 (n_frames, frame_size)。

    行为说明：
    - frame_size/hop 会被限制为 >=1；
    - 若输入长度 < frame_size，会做零填充并返回 1 帧；
    - 若理论上无可取帧，也会兜底返回 1 帧。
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
    """计算帧级 RMS 序列。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    return np.sqrt(np.mean(frames * frames, axis=1))


# -----------------------------
# 经典指标
# -----------------------------
def estimate_noise_rms(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    percentile: float = 10.0,
) -> float:
    """基于低能量分位帧估计噪声 RMS。

    思路：
    1) 先分帧取每帧 RMS；
    2) 取最低 percentile 区间的帧作为“噪声候选”；
    3) 对候选帧 RMS 再做均方根聚合。
    """
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    q = float(np.clip(percentile, 0.0, 100.0))
    thr = np.percentile(frms, q)
    nframes = frms[frms <= thr]
    if nframes.size == 0:
        nframes = np.array([np.min(frms)])
    return _safe_float(np.sqrt(np.mean(nframes**2)), default=0.0)


def snr_db(signal: np.ndarray, noise: Optional[np.ndarray] = None, **kwargs) -> float:
    """计算 SNR(dB)。

    - 若 noise=None：自动估计噪声 RMS；
    - 若 noise 与 signal 同长度：用 (signal-noise) 近似净信号；
    - 否则：直接用 signal 的整体 RMS 作为信号 RMS。
    """
    x = _to_mono_float64(signal)
    if noise is None:
        n_rms = estimate_noise_rms(
            x,
            frame_size=kwargs.get("frame_size", 2048),
            hop=kwargs.get("hop", 1024),
            percentile=kwargs.get("percentile", 10.0),
        )
        s_rms = _safe_float(np.sqrt(np.mean(x**2)), default=0.0)
    else:
        n = _to_mono_float64(noise)
        n_rms = _safe_float(np.sqrt(np.mean(n**2)), default=0.0)
        if n.shape == x.shape:
            clean = x - n
            s_rms = _safe_float(np.sqrt(np.mean(clean**2)), default=0.0)
        else:
            s_rms = _safe_float(np.sqrt(np.mean(x**2)), default=0.0)

    if s_rms <= _EPS or n_rms <= _EPS:
        return float("-inf")
    return _safe_float(20.0 * np.log10(s_rms / n_rms), default=float("-inf"))


def thd_percent(
    signal: np.ndarray,
    samplerate: float,
    n_harmonics: int = 5,
    fmin: float = 50.0,
    fmax: float = 2000.0,
) -> float:
    """估计总谐波失真 THD（百分比）。

    流程：
    1) 在 [fmin, fmax] 内找幅值最大频点作为基频；
    2) 用时域投影估计基频和各次谐波幅值；
    3) THD = sqrt(sum(harmonics^2)) / fundamental * 100。
    """
    x = _to_mono_float64(signal)
    n = x.shape[0]
    if n <= 4 or samplerate <= 0:
        return float("nan")

    n_fft = max(4096, n * 8)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)

    m = (freqs >= fmin) & (freqs <= fmax)
    if not np.any(m):
        return float("nan")

    idxs = np.where(m)[0]
    fund_idx = int(idxs[np.argmax(mag[idxs])])
    fund_f = float(freqs[fund_idx])
    if fund_f <= 0:
        return float("nan")

    t = np.arange(n) / float(samplerate)

    def _amp_at(freq: float) -> float:
        c = np.cos(2.0 * np.pi * freq * t)
        s = np.sin(2.0 * np.pi * freq * t)
        re = 2.0 / n * float(np.sum(x * c))
        im = 2.0 / n * float(np.sum(x * s))
        return float(np.sqrt(re * re + im * im))

    a1 = _amp_at(fund_f)
    if a1 <= _EPS:
        return float("nan")

    harm_sq = 0.0
    for k in range(2, max(2, int(n_harmonics)) + 1):
        fk = fund_f * k
        if fk >= samplerate / 2.0:
            break
        ak = _amp_at(fk)
        harm_sq += ak * ak

    return _safe_float((np.sqrt(harm_sq) / a1) * 100.0, default=float("nan"))


def band_levels_db(
    signal: np.ndarray,
    samplerate: float,
    bands: Optional[List[Tuple[float, float]]] = None,
    ref: float = 1.0,
) -> Dict[str, float]:
    """计算多个频段的能量 dB 值。

    Args:
        signal: 输入信号。
        samplerate: 采样率。
        bands: [(low, high), ...]，单位 Hz。
        ref: dB 参考线性幅值。

    Returns:
        键格式：`"{low}-{high}Hz"`，值为 dB（无能量时为 -inf）。
    """
    if bands is None:
        bands = [(30.0, 150.0), (150.0, 500.0), (500.0, 5000.0)]

    freqs, mag = compute_spectrum(signal, samplerate)
    out: Dict[str, float] = {}
    refv = max(float(ref), _EPS)
    for low, high in bands:
        key = f"{int(low)}-{int(high)}Hz"
        m = (freqs >= low) & (freqs < high)
        if not np.any(m):
            out[key] = float("-inf")
            continue
        v = float(np.sqrt(np.mean(mag[m] ** 2)))
        if v <= _EPS:
            out[key] = float("-inf")
        else:
            out[key] = _safe_float(20.0 * np.log10(v / refv), default=float("-inf"))
    return out


# -----------------------------
# 声卡调校相关指标
# -----------------------------
def frequency_response_deviation_db(
    signal: np.ndarray,
    samplerate: float,
    target_slope_db_per_octave: float = 0.0,
    fmin: float = 20.0,
    fmax: Optional[float] = None,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """估计频响偏离目标曲线的程度（mean/p95/max）。

    说明：
    - 先在频域得到 dB 谱；
    - 构造目标斜率曲线（每倍频程 target_slope_db_per_octave）；
    - 对差值去均值（去掉整体增益偏移），保留“形状偏差”。
    """
    x = _to_mono_float64(signal)
    if samplerate <= 0:
        return {"fr_dev_db_mean": 0.0, "fr_dev_db_p95": 0.0, "fr_dev_db_max": 0.0}
    if fmax is None:
        fmax = samplerate / 2.0

    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    m = (freqs >= fmin) & (freqs <= fmax)
    if not np.any(m):
        return {"fr_dev_db_mean": 0.0, "fr_dev_db_p95": 0.0, "fr_dev_db_max": 0.0}

    f = freqs[m]
    db = 20.0 * np.log10(np.maximum(mag[m], _EPS))
    target = target_slope_db_per_octave * np.log2(np.maximum(f, _EPS) / max(fmin, _EPS))
    dev = db - target
    dev = dev - np.mean(dev)
    adev = np.abs(dev)

    return {
        "fr_dev_db_mean": _safe_float(np.mean(adev)),
        "fr_dev_db_p95": _safe_float(np.percentile(adev, 95)),
        "fr_dev_db_max": _safe_float(np.max(adev)),
    }


def stereo_consistency(
    signal: np.ndarray,
    samplerate: float,
    max_lag_ms: float = 2.0,
) -> Dict[str, float]:
    """评估左右声道一致性。

    返回：
    - lr_level_diff_db: 左右 RMS 电平差（dB）
    - lr_corr: 左右相关系数
    - lr_delay_samples / lr_delay_ms: 左右相对时延
    """
    x = _to_stereo_float64(signal)
    l = x[:, 0]
    r = x[:, 1]

    lr_level_diff_db = _safe_float(
        20.0 * np.log10((np.sqrt(np.mean(l**2)) + _EPS) / (np.sqrt(np.mean(r**2)) + _EPS))
    )

    if np.std(l) <= _EPS or np.std(r) <= _EPS:
        lr_corr = 0.0
    else:
        lr_corr = _safe_float(np.corrcoef(l, r)[0, 1], default=0.0)

    if samplerate <= 0:
        return {
            "lr_level_diff_db": lr_level_diff_db,
            "lr_corr": lr_corr,
            "lr_delay_samples": 0.0,
            "lr_delay_ms": 0.0,
        }

    max_lag = max(1, int(max_lag_ms * 1e-3 * samplerate))
    n = 1 << ((len(l) + len(r) - 1) - 1).bit_length()
    L = np.fft.rfft(l, n=n)
    R = np.fft.rfft(r, n=n)
    c = np.fft.irfft(L * np.conj(R), n=n)
    c = np.concatenate([c[-max_lag:], c[: max_lag + 1]])
    lag = int(np.argmax(np.abs(c)) - max_lag)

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
    """估计工频嗡声（基波+谐波）分量。

    返回字段：
    - hum_50hz_db / hum_100hz_db ...（取决于 mains_freq 与谐波阶数）
    - hum_total_db: 这些分量合成后的总量（RMS 合成）
    """
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)

    out: Dict[str, float] = {}
    ps: List[float] = []
    for k in range(1, max(1, int(n_harmonics)) + 1):
        fk = mains_freq * k
        if fk >= samplerate / 2.0:
            break
        m = (freqs >= fk - bandwidth_hz) & (freqs <= fk + bandwidth_hz)
        a = float(np.sqrt(np.mean(mag[m] ** 2))) if np.any(m) else 0.0
        out[f"hum_{int(round(fk))}hz_db"] = _safe_float(20.0 * np.log10(max(a, _EPS)))
        ps.append(a * a)

    total = float(np.sqrt(np.sum(ps))) if ps else 0.0
    out["hum_total_db"] = _safe_float(20.0 * np.log10(max(total, _EPS)))
    return out


def noise_floor_dbfs(
    signal: np.ndarray,
    frame_size: int = 4096,
    hop: int = 2048,
    percentile: float = 10.0,
) -> Dict[str, float]:
    """估计噪声底（普通与 A-weight 近似）。

    注意：
    这里 A-weight 使用轻量近似（高通 + pre-emphasis），
    用于工程诊断，不等价于严格标准 A-weight 滤波器。
    """
    x = _to_mono_float64(signal)
    nrms = estimate_noise_rms(x, frame_size=frame_size, hop=hop, percentile=percentile)
    base_db = _safe_float(20.0 * np.log10(max(nrms, _EPS)))

    # A-weight 近似信号构造。
    y = np.empty_like(x)
    y[0] = x[0]
    y[1:] = x[1:] - x[:-1]
    y[1:] = y[1:] - 0.95 * y[:-1]
    nrms_a = estimate_noise_rms(y, frame_size=frame_size, hop=hop, percentile=percentile)
    a_db = _safe_float(20.0 * np.log10(max(nrms_a, _EPS)))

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
    """统计削波事件（连续超阈值段）。

    Args:
        clip_threshold: 削波判定阈值（绝对值）。
        min_event_len: 连续样本数至少达到该值才算 1 次事件。
        samplerate: 若提供，则额外计算每秒事件率。
    """
    x = _to_mono_float64(signal)
    th = abs(float(clip_threshold))
    min_event_len = max(1, int(min_event_len))

    mask = np.abs(x) >= th
    count = 0
    run = 0
    for b in mask:
        if b:
            run += 1
        else:
            if run >= min_event_len:
                count += 1
            run = 0
    if run >= min_event_len:
        count += 1

    if samplerate is not None and samplerate > 0:
        rate = float(count / (len(x) / samplerate))
    else:
        rate = 0.0

    return {
        "clip_event_count": float(count),
        "clip_event_rate_per_s": _safe_float(rate),
    }


# -----------------------------
# 时频统计特征
# -----------------------------
def zero_crossing_rate(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
) -> Dict[str, float]:
    """过零率统计（mean/std/median）。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    vals = []
    for f in frames:
        s = np.sign(f)
        s[s == 0] = 1
        vals.append(float(np.mean(s[:-1] != s[1:])) if f.size > 1 else 0.0)
    a = np.asarray(vals, dtype=np.float64)
    return {
        "zcr_mean": _safe_float(np.mean(a)),
        "zcr_std": _safe_float(np.std(a)),
        "zcr_median": _safe_float(np.median(a)),
    }


def spectral_shape_features(
    signal: np.ndarray,
    samplerate: float,
    rolloff_percent: float = 0.85,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """谱形状特征：质心、带宽、滚降、平坦度。"""
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    m = np.maximum(mag, _EPS)
    p = m * m
    ps = float(np.sum(p))
    if ps <= _EPS:
        return {
            "spectral_centroid_hz": 0.0,
            "spectral_bandwidth_hz": 0.0,
            "spectral_rolloff_hz": 0.0,
            "spectral_flatness": 0.0,
        }

    centroid = float(np.sum(freqs * p) / ps)
    bandwidth = float(np.sqrt(np.sum(((freqs - centroid) ** 2) * p) / ps))

    csum = np.cumsum(p)
    target = float(np.clip(rolloff_percent, 0.0, 1.0)) * csum[-1]
    idx = int(np.searchsorted(csum, target))
    idx = min(max(0, idx), len(freqs) - 1)
    rolloff = float(freqs[idx])

    gmean = float(np.exp(np.mean(np.log(m))))
    amean = float(np.mean(m))
    flatness = float(gmean / amean) if amean > _EPS else 0.0

    return {
        "spectral_centroid_hz": _safe_float(centroid),
        "spectral_bandwidth_hz": _safe_float(bandwidth),
        "spectral_rolloff_hz": _safe_float(rolloff),
        "spectral_flatness": _safe_float(flatness),
    }


def spectral_flux(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 1024,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """谱流量（相邻帧归一化谱距离）的统计。"""
    _ = samplerate
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    if frames.shape[0] < 2:
        return {"spectral_flux_mean": 0.0, "spectral_flux_std": 0.0}

    if n_fft is None:
        n_fft = frame_size

    vals = []
    prev = None
    w = np.hanning(frame_size)
    for f in frames:
        X = np.fft.rfft(f * w, n=n_fft)
        m = np.abs(X)
        m = m / (np.linalg.norm(m) + _EPS)
        if prev is not None:
            vals.append(float(np.sqrt(np.sum((m - prev) ** 2))))
        prev = m

    a = np.asarray(vals, dtype=np.float64)
    return {
        "spectral_flux_mean": _safe_float(np.mean(a)),
        "spectral_flux_std": _safe_float(np.std(a)),
    }


def harmonic_ratio(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 1024,
    fmin: float = 50.0,
    fmax: float = 500.0,
) -> Dict[str, float]:
    """谐波比（自相关近似）与 HNR 近似（dB）。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    min_lag = max(1, int(samplerate / max(fmax, 1.0)))
    max_lag = max(min_lag + 1, int(samplerate / max(fmin, 1.0)))

    vals = []
    for f in frames:
        z = f - np.mean(f)
        ac = np.correlate(z, z, mode="full")[len(z) - 1 :]
        if ac[0] <= _EPS:
            vals.append(0.0)
            continue
        end = min(max_lag + 1, ac.size)
        if min_lag >= end:
            vals.append(0.0)
            continue
        peak = float(np.max(ac[min_lag:end]))
        vals.append(max(0.0, peak / float(ac[0])))

    a = np.asarray(vals, dtype=np.float64)
    ratio = _safe_float(np.mean(a), default=0.0)
    if ratio <= 0.0:
        hnr_db = -100.0
    elif ratio >= 1.0:
        hnr_db = 100.0
    else:
        hnr_db = _safe_float(10.0 * np.log10(ratio / max(_EPS, 1.0 - ratio)))
    return {"harmonic_ratio_mean": ratio, "hnr_db_approx": hnr_db}


def autocorr_pitch_confidence(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 1024,
    fmin: float = 50.0,
    fmax: float = 500.0,
) -> Dict[str, float]:
    """基于自相关峰值强度的音高置信度统计。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    min_lag = max(1, int(samplerate / max(fmax, 1.0)))
    max_lag = max(min_lag + 1, int(samplerate / max(fmin, 1.0)))

    vals = []
    for f in frames:
        z = f - np.mean(f)
        ac = np.correlate(z, z, mode="full")[len(z) - 1 :]
        if ac[0] <= _EPS:
            vals.append(0.0)
            continue
        end = min(max_lag + 1, ac.size)
        if min_lag >= end:
            vals.append(0.0)
            continue
        peak = float(np.max(ac[min_lag:end]))
        vals.append(float(np.clip(peak / float(ac[0]), 0.0, 1.0)))

    a = np.asarray(vals, dtype=np.float64)
    return {
        "pitch_confidence_mean": _safe_float(np.mean(a)),
        "pitch_confidence_std": _safe_float(np.std(a)),
    }


def clipping_ratio(signal: np.ndarray, clip_threshold: float = 0.999) -> float:
    """样本级削波比例（|x| >= clip_threshold 的占比）。"""
    x = _to_mono_float64(signal)
    return _safe_float(np.mean(np.abs(x) >= abs(float(clip_threshold))))


def dc_offset(signal: np.ndarray) -> float:
    """直流偏置（样本均值）。"""
    x = _to_mono_float64(signal)
    return _safe_float(np.mean(x))


def envelope_attack_release(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 1024,
    hop: int = 256,
) -> Dict[str, float]:
    """包络攻击/释放速度统计。

    - 先用帧均值绝对值作为包络近似；
    - 再计算相邻包络差分的正/负部分均值。
    """
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    env = np.mean(np.abs(frames), axis=1)
    if env.size < 2 or samplerate <= 0:
        return {"attack_rate_mean": 0.0, "release_rate_mean": 0.0}

    dt = hop / float(samplerate)
    d = np.diff(env) / max(dt, _EPS)
    atk = d[d > 0]
    rel = -d[d < 0]
    return {
        "attack_rate_mean": _safe_float(np.mean(atk)) if atk.size else 0.0,
        "release_rate_mean": _safe_float(np.mean(rel)) if rel.size else 0.0,
    }


def dynamic_range_percentile_db(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    p_low: float = 5.0,
    p_high: float = 95.0,
    ref: float = 1.0,
) -> float:
    """分位动态范围（P_high - P_low, dB）。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    db = 20.0 * np.log10(np.maximum(frms, _EPS) / max(float(ref), _EPS))
    lo = float(np.clip(p_low, 0.0, 100.0))
    hi = float(np.clip(p_high, 0.0, 100.0))
    if hi < lo:
        lo, hi = hi, lo
    return _safe_float(np.percentile(db, hi) - np.percentile(db, lo))


def spectral_contrast(
    signal: np.ndarray,
    samplerate: float,
    n_bands: int = 6,
    fmin: float = 50.0,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """简化谱对比度（每子带 P90-P10）。"""
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    mag_db = 20.0 * np.log10(np.maximum(mag, _EPS))

    nyq = max(1.0, samplerate / 2.0)
    n_bands = max(1, int(n_bands))
    edges = np.geomspace(max(fmin, 1.0), nyq, num=n_bands + 1)

    vals = []
    for i in range(n_bands):
        lo, hi = edges[i], edges[i + 1]
        m = (freqs >= lo) & (freqs < hi)
        if not np.any(m):
            continue
        b = mag_db[m]
        vals.append(float(np.percentile(b, 90) - np.percentile(b, 10)))

    if not vals:
        return {"spectral_contrast_mean_db": 0.0, "spectral_contrast_std_db": 0.0}
    a = np.asarray(vals, dtype=np.float64)
    return {
        "spectral_contrast_mean_db": _safe_float(np.mean(a)),
        "spectral_contrast_std_db": _safe_float(np.std(a)),
    }


def crest_factor_db(signal: np.ndarray, eps: float = _EPS) -> float:
    """峰值因子（dB）= 20*log10(peak/rms)。"""
    x = _to_mono_float64(signal)
    peak = float(np.max(np.abs(x)))
    rms = float(np.sqrt(np.mean(x**2)))
    if peak <= eps or rms <= eps:
        return 0.0
    return _safe_float(20.0 * np.log10(peak / rms))


def short_time_energy_stats(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
) -> Dict[str, float]:
    """短时能量统计（mean/std/median/p10/p90）。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    e = frms**2
    return {
        "ste_mean": _safe_float(np.mean(e)),
        "ste_std": _safe_float(np.std(e)),
        "ste_median": _safe_float(np.median(e)),
        "ste_p10": _safe_float(np.percentile(e, 10)),
        "ste_p90": _safe_float(np.percentile(e, 90)),
    }


def silence_ratio(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    threshold_db: float = -45.0,
    ref: float = 1.0,
) -> float:
    """静音帧占比（帧 RMS dB 低于阈值的比例）。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    db = 20.0 * np.log10(np.maximum(frms, _EPS) / max(float(ref), _EPS))
    return _safe_float(np.mean(db < float(threshold_db)))


def rms_fluctuation_db(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    ref: float = 1.0,
) -> float:
    """帧级 RMS(dB) 波动（标准差）。"""
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    vals = np.array([rms_db(f, ref=ref) for f in frames], dtype=np.float64)
    vals = vals[np.isfinite(vals)]
    if vals.size == 0:
        return 0.0
    return _safe_float(np.std(vals))


# -----------------------------
# 语音/音高特征
# -----------------------------
def yin_f0(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 512,
    fmin: float = 50.0,
    fmax: float = 500.0,
    threshold: float = 0.1,
) -> Tuple[np.ndarray, np.ndarray]:
    """YIN 简化版基频估计，返回 (times, f0s)。"""
    x = _to_mono_float64(signal)
    n = x.shape[0]
    if n < frame_size or samplerate <= 0:
        return np.array([0.0]), np.array([0.0])

    n_minlag = max(1, int(samplerate / max(fmax, 1.0)))
    n_maxlag = max(n_minlag + 1, int(samplerate / max(fmin, 1.0)))

    def _diff_fn(frame: np.ndarray, maxlag: int) -> np.ndarray:
        df = np.zeros(maxlag + 1, dtype=np.float64)
        for tau in range(1, maxlag + 1):
            d = frame[:-tau] - frame[tau:]
            df[tau] = np.sum(d * d)
        return df

    def _cmnd(df: np.ndarray) -> np.ndarray:
        out = np.zeros_like(df)
        out[0] = 1.0
        run = 0.0
        for tau in range(1, len(df)):
            run += df[tau]
            out[tau] = df[tau] * tau / run if run > _EPS else 1.0
        return out

    ts = []
    f0s = []
    win = np.hanning(frame_size)

    for i in range(0, n - frame_size + 1, hop):
        fr = x[i : i + frame_size] * win
        df = _diff_fn(fr, n_maxlag)
        cm = _cmnd(df)

        cand = np.where(cm[n_minlag:] < threshold)[0]
        if cand.size == 0:
            f0 = 0.0
        else:
            tau = cand[0] + n_minlag
            if 1 <= tau < len(cm) - 1:
                a, b, c = cm[tau - 1], cm[tau], cm[tau + 1]
                den = a + c - 2 * b
                if abs(den) > _EPS:
                    tau = tau + (a - c) / (2.0 * den)
            f0 = float(samplerate / tau) if tau > 0 else 0.0

        ts.append((i + frame_size / 2) / samplerate)
        f0s.append(f0)

    return np.asarray(ts, dtype=np.float64), np.asarray(f0s, dtype=np.float64)


def f0_stats(f0s: np.ndarray) -> Dict[str, float]:
    """基频统计：mean / median / valid_ratio。"""
    f = np.asarray(f0s, dtype=np.float64)
    m = f > 0
    if not np.any(m):
        return {"mean": 0.0, "median": 0.0, "valid_ratio": 0.0}
    v = f[m]
    return {
        "mean": _safe_float(np.mean(v)),
        "median": _safe_float(np.median(v)),
        "valid_ratio": _safe_float(np.mean(m)),
    }


def voice_activity_ratio(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    percentile: float = 30.0,
) -> float:
    """基于 RMS 分位阈值的简单 VAD 占比。"""
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    thr = np.percentile(frms, np.clip(percentile, 0.0, 100.0))
    return _safe_float(np.mean(frms > thr))


def wpm_from_transcript(transcript: str, duration_seconds: float) -> float:
    """根据转录文本计算 WPM。"""
    if duration_seconds <= 0:
        return 0.0
    words = len(str(transcript).split())
    return _safe_float(words / (duration_seconds / 60.0))


def wpm_estimate(
    signal: np.ndarray,
    samplerate: float,
    transcript: Optional[str] = None,
    avg_wps: float = 2.0,
) -> float:
    """WPM 估计：优先 transcript，否则基于 VAD。"""
    x = _to_mono_float64(signal)
    if samplerate <= 0:
        return 0.0
    dur = len(x) / float(samplerate)
    if dur <= 0:
        return 0.0
    if transcript is not None:
        return wpm_from_transcript(transcript, dur)
    vad = voice_activity_ratio(x)
    est_words = vad * dur * float(avg_wps)
    return _safe_float(est_words / (dur / 60.0))


def pitch_change_rate(f0s: np.ndarray, hop_seconds: float) -> float:
    """音高变化率（Hz/s）。"""
    if hop_seconds <= 0:
        return 0.0
    f = np.asarray(f0s, dtype=np.float64)
    v = f[f > 0]
    if v.size < 2:
        return 0.0
    return _safe_float(np.mean(np.abs(np.diff(v))) / hop_seconds)


# -----------------------------
# 聚合入口（拆分，防止单函数臃肿）
# -----------------------------
def _extract_level_noise_features(
    x: np.ndarray,
    frame_size: int,
    hop: int,
    noise_percentile: float,
    ref: float,
) -> Dict[str, float]:
    """提取电平/噪声相关特征子集。"""
    feats: Dict[str, float] = {}
    feats["rms_db"] = _safe_float(rms_db(x, ref=ref), default=float("-inf"))
    feats["crest_factor_db"] = crest_factor_db(x)
    feats["clipping_ratio"] = clipping_ratio(x)
    feats["dc_offset"] = dc_offset(x)
    feats["noise_rms_est"] = estimate_noise_rms(
        x, frame_size=frame_size, hop=hop, percentile=noise_percentile
    )
    feats["snr_db_est"] = snr_db(
        x,
        noise=None,
        frame_size=frame_size,
        hop=hop,
        percentile=noise_percentile,
    )
    return feats


def _extract_time_features(
    x: np.ndarray,
    frame_size: int,
    hop: int,
    silence_threshold_db: float,
    ref: float,
) -> Dict[str, float]:
    """提取时域统计特征子集。"""
    feats: Dict[str, float] = {}
    feats.update(zero_crossing_rate(x, frame_size=frame_size, hop=hop))
    feats.update(short_time_energy_stats(x, frame_size=frame_size, hop=hop))
    feats["silence_ratio"] = silence_ratio(
        x,
        frame_size=frame_size,
        hop=hop,
        threshold_db=silence_threshold_db,
        ref=ref,
    )
    feats["rms_fluctuation_db"] = rms_fluctuation_db(
        x, frame_size=frame_size, hop=hop, ref=ref
    )
    feats["dynamic_range_p95_p5_db"] = dynamic_range_percentile_db(
        x, frame_size=frame_size, hop=hop, p_low=5.0, p_high=95.0, ref=ref
    )
    return feats


def _extract_frequency_features(
    x: np.ndarray,
    samplerate: float,
    frame_size: int,
    hop: int,
    rolloff_percent: float,
) -> Dict[str, float]:
    """提取频域统计特征子集。"""
    feats: Dict[str, float] = {}
    feats.update(
        spectral_shape_features(
            x, samplerate=samplerate, rolloff_percent=rolloff_percent
        )
    )
    feats.update(
        spectral_flux(x, samplerate=samplerate, frame_size=frame_size, hop=hop)
    )
    feats.update(
        harmonic_ratio(x, samplerate=samplerate, frame_size=frame_size, hop=hop)
    )
    feats.update(
        autocorr_pitch_confidence(
            x, samplerate=samplerate, frame_size=frame_size, hop=hop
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
    feats.update(spectral_contrast(x, samplerate=samplerate))
    return feats


def _extract_calibration_features(
    signal: np.ndarray,
    x_mono: np.ndarray,
    samplerate: float,
    frame_size: int,
    hop: int,
    noise_percentile: float,
) -> Dict[str, float]:
    """提取声卡调校相关特征子集。"""
    feats: Dict[str, float] = {}
    feats.update(frequency_response_deviation_db(x_mono, samplerate=samplerate))
    feats.update(
        hum_components_db(
            x_mono,
            samplerate=samplerate,
            mains_freq=50.0,
            n_harmonics=6,
            bandwidth_hz=1.0,
        )
    )
    feats.update(
        noise_floor_dbfs(
            x_mono,
            frame_size=max(frame_size, 4096),
            hop=max(hop, 2048),
            percentile=noise_percentile,
        )
    )
    feats.update(
        clipping_events(
            x_mono, clip_threshold=0.999, min_event_len=2, samplerate=samplerate
        )
    )
    feats.update(stereo_consistency(signal, samplerate=samplerate, max_lag_ms=2.0))
    return feats


def _extract_band_features(x: np.ndarray, samplerate: float) -> Dict[str, float]:
    """提取固定频段能量特征子集。"""
    feats: Dict[str, float] = {}
    for k, v in band_levels_db(x, samplerate=samplerate).items():
        feats[f"band_{k}"] = float(v)
    return feats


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
    """统一特征提取入口（扁平字典）。

    设计为“总装函数”：
    - 自身只做流程编排；
    - 具体逻辑拆分到多个 helper，避免超大函数臃肿。
    """
    x = _to_mono_float64(signal)
    feats: Dict[str, float] = {}

    feats.update(
        _extract_level_noise_features(
            x=x,
            frame_size=frame_size,
            hop=hop,
            noise_percentile=noise_percentile,
            ref=ref,
        )
    )
    feats.update(
        _extract_time_features(
            x=x,
            frame_size=frame_size,
            hop=hop,
            silence_threshold_db=silence_threshold_db,
            ref=ref,
        )
    )
    feats.update(
        _extract_frequency_features(
            x=x,
            samplerate=samplerate,
            frame_size=frame_size,
            hop=hop,
            rolloff_percent=rolloff_percent,
        )
    )
    feats.update(
        _extract_calibration_features(
            signal=signal,
            x_mono=x,
            samplerate=samplerate,
            frame_size=frame_size,
            hop=hop,
            noise_percentile=noise_percentile,
        )
    )
    feats.update(_extract_band_features(x, samplerate=samplerate))

    return feats


# 对外公开 API 列表（按功能分组）
__all__ = [
    # classic
    "snr_db",
    "thd_percent",
    "band_levels_db",
    "estimate_noise_rms",
    # calibration
    "frequency_response_deviation_db",
    "stereo_consistency",
    "hum_components_db",
    "noise_floor_dbfs",
    "clipping_events",
    # time/freq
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
    # voice
    "yin_f0",
    "f0_stats",
    "voice_activity_ratio",
    "wpm_from_transcript",
    "wpm_estimate",
    "pitch_change_rate",
]
