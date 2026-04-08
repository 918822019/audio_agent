# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/features/calibration.py
from __future__ import annotations

from typing import Dict, Optional

import numpy as np

from ..fft import compute_spectrum
from .common import _EPS, _safe_float, _to_mono_float64, _to_stereo_float64
from .quality import estimate_noise_rms


def frequency_response_deviation_db(
    signal: np.ndarray,
    samplerate: float,
    target_slope_db_per_octave: float = 0.0,
    fmin: float = 20.0,
    fmax: Optional[float] = None,
    n_fft: Optional[int] = None,
) -> Dict[str, float]:
    """执行 `frequency_response_deviation_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        target_slope_db_per_octave (Any): 参数说明。
        fmin (Any): 参数说明。
        fmax (Any): 参数说明。
        n_fft (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    if samplerate <= 0:
        return {
            "fr_dev_db_mean": 0.0,
            "fr_dev_db_p95": 0.0,
            "fr_dev_db_max": 0.0,
        }
    if fmax is None:
        fmax = samplerate / 2.0

    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)
    m = (freqs >= fmin) & (freqs <= fmax)
    if not np.any(m):
        return {
            "fr_dev_db_mean": 0.0,
            "fr_dev_db_p95": 0.0,
            "fr_dev_db_max": 0.0,
        }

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
    """执行 `stereo_consistency` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        max_lag_ms (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_stereo_float64(signal)
    left = x[:, 0]
    right = x[:, 1]

    lr_level_diff_db = _safe_float(
        20.0
        * np.log10(
            (np.sqrt(np.mean(left**2)) + _EPS) / (np.sqrt(np.mean(right**2)) + _EPS)
        )
    )

    if np.std(left) <= _EPS or np.std(right) <= _EPS:
        lr_corr = 0.0
    else:
        lr_corr = _safe_float(np.corrcoef(left, right)[0, 1], default=0.0)

    if samplerate <= 0:
        return {
            "lr_level_diff_db": lr_level_diff_db,
            "lr_corr": lr_corr,
            "lr_delay_samples": 0.0,
            "lr_delay_ms": 0.0,
        }

    max_lag = max(1, int(max_lag_ms * 1e-3 * samplerate))
    n = 1 << ((len(left) + len(right) - 1) - 1).bit_length()
    L = np.fft.rfft(left, n=n)
    R = np.fft.rfft(right, n=n)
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
    """执行 `hum_components_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        mains_freq (Any): 参数说明。
        n_harmonics (Any): 参数说明。
        bandwidth_hz (Any): 参数说明。
        n_fft (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    freqs, mag = compute_spectrum(x, samplerate, n_fft=n_fft)

    out: Dict[str, float] = {}
    ps = []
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
    """执行 `noise_floor_dbfs` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        percentile (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    nrms = estimate_noise_rms(
        x,
        frame_size=frame_size,
        hop=hop,
        percentile=percentile,
    )
    base_db = _safe_float(20.0 * np.log10(max(nrms, _EPS)))

    y = np.empty_like(x)
    y[0] = x[0]
    y[1:] = x[1:] - x[:-1]
    y[1:] = y[1:] - 0.95 * y[:-1]
    nrms_a = estimate_noise_rms(
        y,
        frame_size=frame_size,
        hop=hop,
        percentile=percentile,
    )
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
    """执行 `clipping_events` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        clip_threshold (Any): 参数说明。
        min_event_len (Any): 参数说明。
        samplerate (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    th = abs(float(clip_threshold))
    min_event_len = max(1, int(min_event_len))

    mask = np.abs(x) >= th
    count = 0
    run = 0
    for is_clipped in mask:
        if is_clipped:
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
