# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/features/__init__.py
from .calibration import (
    clipping_events,
    frequency_response_deviation_db,
    hum_components_db,
    noise_floor_dbfs,
    stereo_consistency,
)
from .pipeline import extract_features
from .quality import band_levels_db, estimate_noise_rms, snr_db, thd_percent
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
from .voice import (
    f0_stats,
    pitch_change_rate,
    voice_activity_ratio,
    wpm_estimate,
    wpm_from_transcript,
    yin_f0,
)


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
    "yin_f0",
    "f0_stats",
    "voice_activity_ratio",
    "wpm_from_transcript",
    "wpm_estimate",
    "pitch_change_rate",
]
