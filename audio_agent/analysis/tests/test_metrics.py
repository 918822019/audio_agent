# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/tests/test_metrics.py
"""metrics 模块单元测试。

覆盖目标：
- 经典质量指标（SNR/THD/频段能量）
- 声卡调校相关指标（频响偏差/工频/立体声一致性/噪声底/削波事件）
- 时频统计特征（ZCR/谱形状/谱流量/谱对比度等）
- 聚合入口 `extract_features` 的输出完整性

测试风格说明：
- 大多数断言采用“相对关系 + 合理范围”，避免对具体实现细节过拟合；
- 统一采样率 FS=48000；
- 使用固定随机种子确保可复现。
"""

import numpy as np
from audio_agent.analysis import (
    autocorr_pitch_confidence,
    band_levels_db,
    clipping_events,
    clipping_ratio,
    crest_factor_db,
    dc_offset,
    dynamic_range_percentile_db,
    envelope_attack_release,
    estimate_noise_rms,
    extract_features,
    frequency_response_deviation_db,
    harmonic_ratio,
    hum_components_db,
    noise_floor_dbfs,
    rms_fluctuation_db,
    silence_ratio,
    snr_db,
    spectral_contrast,
    spectral_flux,
    spectral_shape_features,
    stereo_consistency,
    short_time_energy_stats,
    thd_percent,
    zero_crossing_rate,
)

# 全局采样率（Hz）
FS = 48000


# 函数 `_t`：自动注释模板，需补充详细说明（Google 风格）。
def _t(sec: float) -> np.ndarray:
    """生成 [0, sec) 的时间轴，步长 1/FS。"""
    return np.arange(0, sec, 1.0 / FS)


# 函数 `test_snr_with_explicit_noise`：自动注释模板，需补充详细说明（Google 风格）。
def test_snr_with_explicit_noise():
    """显式给定噪声时，SNR 应与手工公式一致。"""
    t = _t(1.0)
    sig = 0.5 * np.sin(2 * np.pi * 1000.0 * t)
    rng = np.random.RandomState(0)
    noise = 0.05 * rng.randn(t.size)
    mix = sig + noise

    expected = 20.0 * np.log10(np.sqrt(np.mean(sig**2)) / np.sqrt(np.mean(noise**2)))
    got = snr_db(mix, noise=noise)
    assert np.isfinite(got)
    assert abs(got - expected) < 1e-6


# 函数 `test_snr_estimate_noise_from_quiet_frames`：自动注释模板，需补充详细说明（Google 风格）。
def test_snr_estimate_noise_from_quiet_frames():
    """自动估噪应能从静音段恢复接近真实噪声 RMS。"""
    rng = np.random.RandomState(1)
    quiet = 0.01 * rng.randn(FS)
    tone = 0.5 * np.sin(2 * np.pi * 440.0 * _t(1.0))
    sig = np.concatenate([quiet, tone + 0.01 * rng.randn(FS)])

    est = estimate_noise_rms(sig, frame_size=2048, hop=1024, percentile=10.0)
    assert abs(est - np.sqrt(np.mean(quiet**2))) < 5e-3


# 函数 `test_thd_for_pure_sine_is_small`：自动注释模板，需补充详细说明（Google 风格）。
def test_thd_for_pure_sine_is_small():
    """纯正弦 THD 应接近 0（允许少量数值误差）。"""
    sig = np.sin(2 * np.pi * 440.0 * _t(1.0))
    thd = thd_percent(sig, FS, n_harmonics=6, fmin=50.0, fmax=2000.0)
    assert thd < 1.0


# 函数 `test_thd_known_harmonics`：自动注释模板，需补充详细说明（Google 风格）。
def test_thd_known_harmonics():
    """已知谐波幅值时，THD 应接近理论值。"""
    t = _t(1.0)
    a1, a2, a3 = 1.0, 0.1, 0.05
    sig = (
        a1 * np.sin(2 * np.pi * 300.0 * t)
        + a2 * np.sin(2 * np.pi * 600.0 * t)
        + a3 * np.sin(2 * np.pi * 900.0 * t)
    )
    expected = np.sqrt(a2**2 + a3**2) / a1 * 100.0
    got = thd_percent(sig, FS, n_harmonics=5, fmin=100.0, fmax=1000.0)
    assert abs(got - expected) < 1.5


# 函数 `test_band_levels_identify_dominant_band`：自动注释模板，需补充详细说明（Google 风格）。
def test_band_levels_identify_dominant_band():
    """频段能量应反映构造信号中的主导频率分量。"""
    t = _t(1.0)
    sig = (
        1.0 * np.sin(2 * np.pi * 100.0 * t)
        + 0.5 * np.sin(2 * np.pi * 300.0 * t)
        + 0.2 * np.sin(2 * np.pi * 1000.0 * t)
    )
    levels = band_levels_db(sig, FS)
    assert levels["30-150Hz"] > levels["150-500Hz"] > levels["500-5000Hz"]


# 函数 `test_frequency_response_deviation_returns_nonnegative_stats`：自动注释模板，需补充详细说明（Google 风格）。
def test_frequency_response_deviation_returns_nonnegative_stats():
    """频响偏离统计应满足基本大小关系。"""
    sig = np.sin(2 * np.pi * 1000.0 * _t(1.0))
    fr = frequency_response_deviation_db(sig, FS)
    assert fr["fr_dev_db_mean"] >= 0.0
    assert fr["fr_dev_db_p95"] >= fr["fr_dev_db_mean"]
    assert fr["fr_dev_db_max"] >= fr["fr_dev_db_p95"]


# 函数 `test_stereo_consistency_basic`：自动注释模板，需补充详细说明（Google 风格）。
def test_stereo_consistency_basic():
    """左右完全相同时：电平差接近 0，相关性很高。"""
    t = _t(1.0)
    l = np.sin(2 * np.pi * 440.0 * t)
    r = np.sin(2 * np.pi * 440.0 * t)
    x = np.stack([l, r], axis=1)
    st = stereo_consistency(x, FS)
    assert abs(st["lr_level_diff_db"]) < 0.5
    assert st["lr_corr"] > 0.9


# 函数 `test_hum_components_detects_50hz`：自动注释模板，需补充详细说明（Google 风格）。
def test_hum_components_detects_50hz():
    """50Hz 纯嗡声应在对应工频分量上有明显响应。"""
    hum = 0.1 * np.sin(2 * np.pi * 50.0 * _t(1.0))
    hm = hum_components_db(hum, FS, mains_freq=50.0, n_harmonics=3)
    assert "hum_50hz_db" in hm
    assert hm["hum_50hz_db"] > hm["hum_total_db"] - 3.5


# 函数 `test_noise_floor_returns_finite_values`：自动注释模板，需补充详细说明（Google 风格）。
def test_noise_floor_returns_finite_values():
    """噪声底估计应返回有限数值。"""
    rng = np.random.RandomState(3)
    x = 0.01 * rng.randn(FS)
    nf = noise_floor_dbfs(x)
    assert np.isfinite(nf["noise_floor_dbfs"])
    assert np.isfinite(nf["noise_floor_a_weighted_dbfs"])


# 函数 `test_clipping_events_counts_runs`：自动注释模板，需补充详细说明（Google 风格）。
def test_clipping_events_counts_runs():
    """连续超阈值段应被正确计为削波事件。"""
    x = np.array([0.0, 1.0, 1.0, 0.5, -1.0, -1.0, -1.0, 0.0], dtype=np.float64)
    ce = clipping_events(x, clip_threshold=0.999, min_event_len=2, samplerate=8.0)
    assert ce["clip_event_count"] == 2.0
    assert ce["clip_event_rate_per_s"] > 0.0


# 函数 `test_zero_crossing_rate_higher_for_high_freq`：自动注释模板，需补充详细说明（Google 风格）。
def test_zero_crossing_rate_higher_for_high_freq():
    """高频正弦的过零率应高于低频正弦。"""
    t = _t(1.0)
    low = np.sin(2 * np.pi * 100.0 * t)
    high = np.sin(2 * np.pi * 2000.0 * t)
    assert zero_crossing_rate(high)["zcr_mean"] > zero_crossing_rate(low)["zcr_mean"]


# 函数 `test_spectral_shape_features_sine_around_expected_centroid`：自动注释模板，需补充详细说明（Google 风格）。
def test_spectral_shape_features_sine_around_expected_centroid():
    """单频正弦的谱质心应接近其基频。"""
    f0 = 1000.0
    sig = np.sin(2 * np.pi * f0 * _t(1.0))
    feats = spectral_shape_features(sig, FS)
    assert abs(feats["spectral_centroid_hz"] - f0) < 150.0
    assert feats["spectral_rolloff_hz"] > 0
    assert feats["spectral_flatness"] >= 0.0


# 函数 `test_crest_factor_of_sine_close_to_3db`：自动注释模板，需补充详细说明（Google 风格）。
def test_crest_factor_of_sine_close_to_3db():
    """正弦波峰值因子理论约 3.01 dB。"""
    sig = np.sin(2 * np.pi * 440.0 * _t(1.0))
    assert abs(crest_factor_db(sig) - 3.0103) < 0.3


# 函数 `test_short_time_energy_stats_and_fluctuation_nonnegative`：自动注释模板，需补充详细说明（Google 风格）。
def test_short_time_energy_stats_and_fluctuation_nonnegative():
    """能量统计与波动指标应非负。"""
    sig = 0.1 * np.sin(2 * np.pi * 440.0 * _t(1.0))
    stats = short_time_energy_stats(sig)
    assert stats["ste_mean"] >= 0.0
    assert stats["ste_std"] >= 0.0
    assert rms_fluctuation_db(sig) >= 0.0


# 函数 `test_silence_ratio_detects_half_silence`：自动注释模板，需补充详细说明（Google 风格）。
def test_silence_ratio_detects_half_silence():
    """前半静音后半有声，静音占比应接近 0.5。"""
    sig = np.zeros(FS * 2, dtype=np.float64)
    sig[FS:] = 0.5 * np.sin(2 * np.pi * 440.0 * _t(1.0))
    r = silence_ratio(sig, threshold_db=-40.0)
    assert 0.35 < r < 0.65


# 函数 `test_spectral_flux_higher_for_am_signal_than_stationary_tone`：自动注释模板，需补充详细说明（Google 风格）。
def test_spectral_flux_higher_for_am_signal_than_stationary_tone():
    """幅度调制信号通常比稳态正弦有更高谱流量。"""
    t = _t(1.0)
    st = np.sin(2 * np.pi * 440.0 * t)
    am = (0.5 + 0.5 * np.sin(2 * np.pi * 6.0 * t)) * np.sin(2 * np.pi * 440.0 * t)
    assert (
        spectral_flux(am, FS)["spectral_flux_mean"]
        >= spectral_flux(st, FS)["spectral_flux_mean"]
    )


# 函数 `test_harmonic_ratio_higher_for_tone_than_noise`：自动注释模板，需补充详细说明（Google 风格）。
def test_harmonic_ratio_higher_for_tone_than_noise():
    """纯音的谐波性应高于白噪声。"""
    t = _t(1.0)
    tone = np.sin(2 * np.pi * 220.0 * t)
    rng = np.random.RandomState(2)
    noise = rng.randn(t.size) * 0.3
    assert (
        harmonic_ratio(tone, FS)["harmonic_ratio_mean"]
        > harmonic_ratio(noise, FS)["harmonic_ratio_mean"]
    )


# 函数 `test_autocorr_pitch_confidence_for_tone_is_reasonable`：自动注释模板，需补充详细说明（Google 风格）。
def test_autocorr_pitch_confidence_for_tone_is_reasonable():
    """稳定纯音应有较高音高置信度。"""
    tone = np.sin(2 * np.pi * 220.0 * _t(1.0))
    conf = autocorr_pitch_confidence(tone, FS)["pitch_confidence_mean"]
    assert 0.2 <= conf <= 1.0


# 函数 `test_clipping_ratio_and_dc_offset`：自动注释模板，需补充详细说明（Google 风格）。
def test_clipping_ratio_and_dc_offset():
    """削波比例与 DC 偏置基础正确性。"""
    x = np.array([0.0, 1.0, -1.0, 0.9995, -0.9995, 0.1], dtype=np.float64)
    assert clipping_ratio(x, clip_threshold=0.999) > 0.0
    assert abs(dc_offset(x + 0.2) - (np.mean(x) + 0.2)) < 1e-12


# 函数 `test_envelope_attack_release_and_dynamic_range_percentile`：自动注释模板，需补充详细说明（Google 风格）。
def test_envelope_attack_release_and_dynamic_range_percentile():
    """包络起伏与分位动态范围应能反映渐强渐弱信号。"""
    t = _t(2.0)
    env = np.concatenate(
        [
            np.linspace(0.1, 1.0, FS, endpoint=False),
            np.linspace(1.0, 0.1, FS, endpoint=False),
        ]
    )
    sig = env * np.sin(2 * np.pi * 220.0 * t)
    ar = envelope_attack_release(sig, FS)
    dr = dynamic_range_percentile_db(sig)
    assert ar["attack_rate_mean"] >= 0.0
    assert ar["release_rate_mean"] >= 0.0
    assert dr > 0.0


# 函数 `test_spectral_contrast_nonnegative`：自动注释模板，需补充详细说明（Google 风格）。
def test_spectral_contrast_nonnegative():
    """谱对比度统计值应非负。"""
    sig = np.sin(2 * np.pi * 440.0 * _t(1.0))
    sc = spectral_contrast(sig, FS)
    assert sc["spectral_contrast_mean_db"] >= 0.0


# 函数 `test_extract_features_contains_expected_keys`：自动注释模板，需补充详细说明（Google 风格）。
def test_extract_features_contains_expected_keys():
    """聚合入口应产出关键特征字段。"""
    sig = 0.5 * np.sin(2 * np.pi * 440.0 * _t(1.0))
    feats = extract_features(sig, FS)
    keys = {
        "rms_db",
        "crest_factor_db",
        "clipping_ratio",
        "dc_offset",
        "noise_rms_est",
        "snr_db_est",
        "zcr_mean",
        "ste_mean",
        "silence_ratio",
        "rms_fluctuation_db",
        "dynamic_range_p95_p5_db",
        "spectral_centroid_hz",
        "spectral_bandwidth_hz",
        "spectral_rolloff_hz",
        "spectral_flatness",
        "spectral_flux_mean",
        "harmonic_ratio_mean",
        "pitch_confidence_mean",
        "attack_rate_mean",
        "release_rate_mean",
        "spectral_contrast_mean_db",
        "fr_dev_db_mean",
        "lr_level_diff_db",
        "lr_corr",
        "hum_total_db",
        "noise_floor_dbfs",
        "clip_event_count",
        "band_30-150Hz",
        "band_150-500Hz",
        "band_500-5000Hz",
    }
    assert keys.issubset(set(feats.keys()))
    assert np.isfinite(feats["rms_db"])
