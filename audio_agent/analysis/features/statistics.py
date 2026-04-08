# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/features/statistics.py
from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from ..dynamics import rms_db
from ..fft import compute_spectrum
from .common import (
    _EPS,
    _frame_rms,
    _frame_signal,
    _safe_float,
    _to_mono_float64,
)


def zero_crossing_rate(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
) -> Dict[str, float]:
    """执行 `zero_crossing_rate` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    vals = []
    for frame in frames:
        signs = np.sign(frame)
        signs[signs == 0] = 1
        vals.append(float(np.mean(signs[:-1] != signs[1:])) if frame.size > 1 else 0.0)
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
    """执行 `spectral_shape_features` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        rolloff_percent (Any): 参数说明。
        n_fft (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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
    """执行 `spectral_flux` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        n_fft (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    _ = samplerate
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    if frames.shape[0] < 2:
        return {"spectral_flux_mean": 0.0, "spectral_flux_std": 0.0}

    if n_fft is None:
        n_fft = frame_size

    vals = []
    prev = None
    window = np.hanning(frame_size)
    for frame in frames:
        spectrum = np.fft.rfft(frame * window, n=n_fft)
        mag = np.abs(spectrum)
        mag = mag / (np.linalg.norm(mag) + _EPS)
        if prev is not None:
            vals.append(float(np.sqrt(np.sum((mag - prev) ** 2))))
        prev = mag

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
    """执行 `harmonic_ratio` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        fmin (Any): 参数说明。
        fmax (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    min_lag = max(1, int(samplerate / max(fmax, 1.0)))
    max_lag = max(min_lag + 1, int(samplerate / max(fmin, 1.0)))

    vals = []
    for frame in frames:
        centered = frame - np.mean(frame)
        ac = np.correlate(centered, centered, mode="full")[len(centered) - 1 :]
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
    """执行 `autocorr_pitch_confidence` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        fmin (Any): 参数说明。
        fmax (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    min_lag = max(1, int(samplerate / max(fmax, 1.0)))
    max_lag = max(min_lag + 1, int(samplerate / max(fmin, 1.0)))

    vals = []
    for frame in frames:
        centered = frame - np.mean(frame)
        ac = np.correlate(centered, centered, mode="full")[len(centered) - 1 :]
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
    """执行 `clipping_ratio` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        clip_threshold (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    return _safe_float(np.mean(np.abs(x) >= abs(float(clip_threshold))))


def dc_offset(signal: np.ndarray) -> float:
    """执行 `dc_offset` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    return _safe_float(np.mean(x))


def envelope_attack_release(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 1024,
    hop: int = 256,
) -> Dict[str, float]:
    """执行 `envelope_attack_release` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    env = np.mean(np.abs(frames), axis=1)
    if env.size < 2 or samplerate <= 0:
        return {"attack_rate_mean": 0.0, "release_rate_mean": 0.0}

    dt = hop / float(samplerate)
    delta = np.diff(env) / max(dt, _EPS)
    attack = delta[delta > 0]
    release = -delta[delta < 0]
    return {
        "attack_rate_mean": (_safe_float(np.mean(attack)) if attack.size else 0.0),
        "release_rate_mean": (_safe_float(np.mean(release)) if release.size else 0.0),
    }


def dynamic_range_percentile_db(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    p_low: float = 5.0,
    p_high: float = 95.0,
    ref: float = 1.0,
) -> float:
    """执行 `dynamic_range_percentile_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        p_low (Any): 参数说明。
        p_high (Any): 参数说明。
        ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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
    """执行 `spectral_contrast` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        n_bands (Any): 参数说明。
        fmin (Any): 参数说明。
        n_fft (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    mag_db = 20.0 * np.log10(np.maximum(mag, _EPS))

    nyq = max(1.0, samplerate / 2.0)
    n_bands = max(1, int(n_bands))
    edges = np.geomspace(max(fmin, 1.0), nyq, num=n_bands + 1)

    vals = []
    for index in range(n_bands):
        low, high = edges[index], edges[index + 1]
        m = (freqs >= low) & (freqs < high)
        if not np.any(m):
            continue
        band = mag_db[m]
        vals.append(float(np.percentile(band, 90) - np.percentile(band, 10)))

    if not vals:
        return {
            "spectral_contrast_mean_db": 0.0,
            "spectral_contrast_std_db": 0.0,
        }
    a = np.asarray(vals, dtype=np.float64)
    return {
        "spectral_contrast_mean_db": _safe_float(np.mean(a)),
        "spectral_contrast_std_db": _safe_float(np.std(a)),
    }


def crest_factor_db(signal: np.ndarray, eps: float = _EPS) -> float:
    """执行 `crest_factor_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        eps (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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
    """执行 `short_time_energy_stats` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    energy = frms**2
    return {
        "ste_mean": _safe_float(np.mean(energy)),
        "ste_std": _safe_float(np.std(energy)),
        "ste_median": _safe_float(np.median(energy)),
        "ste_p10": _safe_float(np.percentile(energy, 10)),
        "ste_p90": _safe_float(np.percentile(energy, 90)),
    }


def silence_ratio(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    threshold_db: float = -45.0,
    ref: float = 1.0,
) -> float:
    """执行 `silence_ratio` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        threshold_db (Any): 参数说明。
        ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    db = 20.0 * np.log10(np.maximum(frms, _EPS) / max(float(ref), _EPS))
    return _safe_float(np.mean(db < float(threshold_db)))


def rms_fluctuation_db(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    ref: float = 1.0,
) -> float:
    """执行 `rms_fluctuation_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frames = _frame_signal(signal, frame_size=frame_size, hop=hop)
    vals = np.array(
        [rms_db(frame, ref=ref) for frame in frames],
        dtype=np.float64,
    )
    vals = vals[np.isfinite(vals)]
    if vals.size == 0:
        return 0.0
    return _safe_float(np.std(vals))
