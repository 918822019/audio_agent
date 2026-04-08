# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/features/pipeline.py
from __future__ import annotations

from typing import Dict

import numpy as np

from ..dynamics import rms_db
from .calibration import (
    clipping_events,
    frequency_response_deviation_db,
    hum_components_db,
    noise_floor_dbfs,
    stereo_consistency,
)
from .common import _safe_float, _to_mono_float64
from .quality import band_levels_db, estimate_noise_rms, snr_db
from .statistics import (
    autocorr_pitch_confidence,
    clipping_ratio,
    crest_factor_db,
    dc_offset,
    dynamic_range_percentile_db,
    envelope_attack_release,
    harmonic_ratio,
    rms_fluctuation_db,
    short_time_energy_stats,
    silence_ratio,
    spectral_contrast,
    spectral_flux,
    spectral_shape_features,
    zero_crossing_rate,
)


def _extract_level_noise_features(
    x: np.ndarray,
    frame_size: int,
    hop: int,
    noise_percentile: float,
    ref: float,
) -> Dict[str, float]:
    """执行 `_extract_level_noise_features` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        x (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        noise_percentile (Any): 参数说明。
        ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    feats: Dict[str, float] = {}
    feats["rms_db"] = _safe_float(rms_db(x, ref=ref), default=float("-inf"))
    feats["crest_factor_db"] = crest_factor_db(x)
    feats["clipping_ratio"] = clipping_ratio(x)
    feats["dc_offset"] = dc_offset(x)
    feats["noise_rms_est"] = estimate_noise_rms(
        x,
        frame_size=frame_size,
        hop=hop,
        percentile=noise_percentile,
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
    """执行 `_extract_time_features` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        x (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        silence_threshold_db (Any): 参数说明。
        ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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
        x,
        frame_size=frame_size,
        hop=hop,
        ref=ref,
    )
    feats["dynamic_range_p95_p5_db"] = dynamic_range_percentile_db(
        x,
        frame_size=frame_size,
        hop=hop,
        p_low=5.0,
        p_high=95.0,
        ref=ref,
    )
    return feats


def _extract_frequency_features(
    x: np.ndarray,
    samplerate: float,
    frame_size: int,
    hop: int,
    rolloff_percent: float,
) -> Dict[str, float]:
    """执行 `_extract_frequency_features` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        x (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        rolloff_percent (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    feats: Dict[str, float] = {}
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
    """执行 `_extract_calibration_features` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        x_mono (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        noise_percentile (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    feats: Dict[str, float] = {}
    feats.update(
        frequency_response_deviation_db(
            x_mono,
            samplerate=samplerate,
        )
    )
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
            x_mono,
            clip_threshold=0.999,
            min_event_len=2,
            samplerate=samplerate,
        )
    )
    feats.update(
        stereo_consistency(
            signal,
            samplerate=samplerate,
            max_lag_ms=2.0,
        )
    )
    return feats


def _extract_band_features(
    x: np.ndarray,
    samplerate: float,
) -> Dict[str, float]:
    """执行 `_extract_band_features` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        x (Any): 参数说明。
        samplerate (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    feats: Dict[str, float] = {}
    for key, value in band_levels_db(x, samplerate=samplerate).items():
        feats[f"band_{key}"] = float(value)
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
    """提取features。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        noise_percentile (Any): 参数说明。
        silence_threshold_db (Any): 参数说明。
        rolloff_percent (Any): 参数说明。
        ref (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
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
