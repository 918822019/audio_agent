# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/features/quality.py
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import numpy as np

from ..fft import compute_spectrum
from .common import _EPS, _frame_rms, _safe_float, _to_mono_float64


def estimate_noise_rms(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    percentile: float = 10.0,
) -> float:
    """执行 `estimate_noise_rms` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        percentile (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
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


def snr_db(
    signal: np.ndarray,
    noise: Optional[np.ndarray] = None,
    **kwargs,
) -> float:
    """执行 `snr_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        noise (Any): 参数说明。
        **kwargs (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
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
    """执行 `thd_percent` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        n_harmonics (Any): 参数说明。
        fmin (Any): 参数说明。
        fmax (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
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
        """执行 `_amp_at` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            freq (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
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
    """执行 `band_levels_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        bands (Any): 参数说明。
        ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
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
            out[key] = _safe_float(
                20.0 * np.log10(v / refv),
                default=float("-inf"),
            )
    return out
