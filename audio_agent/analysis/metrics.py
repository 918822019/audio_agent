# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/metrics.py
"""analysis.metrics 兼容入口。

canonical 实现已下沉到 analysis.features。
这个模块只保留稳定导入路径，避免外部调用方在结构收紧后失效。
"""

from . import features as _features


autocorr_pitch_confidence = _features.autocorr_pitch_confidence
band_levels_db = _features.band_levels_db
clipping_events = _features.clipping_events
clipping_ratio = _features.clipping_ratio
crest_factor_db = _features.crest_factor_db
dc_offset = _features.dc_offset
dynamic_range_percentile_db = _features.dynamic_range_percentile_db
envelope_attack_release = _features.envelope_attack_release
estimate_noise_rms = _features.estimate_noise_rms
extract_features = _features.extract_features
f0_stats = _features.f0_stats
frequency_response_deviation_db = _features.frequency_response_deviation_db
harmonic_ratio = _features.harmonic_ratio
hum_components_db = _features.hum_components_db
noise_floor_dbfs = _features.noise_floor_dbfs
pitch_change_rate = _features.pitch_change_rate
rms_fluctuation_db = _features.rms_fluctuation_db
short_time_energy_stats = _features.short_time_energy_stats
silence_ratio = _features.silence_ratio
snr_db = _features.snr_db
spectral_contrast = _features.spectral_contrast
spectral_flux = _features.spectral_flux
spectral_shape_features = _features.spectral_shape_features
stereo_consistency = _features.stereo_consistency
thd_percent = _features.thd_percent
voice_activity_ratio = _features.voice_activity_ratio
wpm_estimate = _features.wpm_estimate
wpm_from_transcript = _features.wpm_from_transcript
yin_f0 = _features.yin_f0
zero_crossing_rate = _features.zero_crossing_rate

__all__ = list(_features.__all__)
