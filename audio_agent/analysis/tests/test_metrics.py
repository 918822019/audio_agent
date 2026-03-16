import numpy as np
from audio_agent.analysis import (
    snr_db,
    thd_percent,
    band_levels_db,
    estimate_noise_rms,
    zero_crossing_rate,
    spectral_shape_features,
    crest_factor_db,
    short_time_energy_stats,
    silence_ratio,
    rms_fluctuation_db,
    extract_features,
)


FS = 48000


def test_snr_with_explicit_noise():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = 0.5 * np.sin(2 * np.pi * 1000.0 * t)
    rng = np.random.RandomState(0)
    noise = 0.05 * rng.randn(t.size)
    mix = sig + noise

    expected = 20.0 * np.log10(np.sqrt(np.mean(sig**2)) / np.sqrt(np.mean(noise**2)))
    got = snr_db(mix, noise=noise)
    assert np.isfinite(got)
    assert abs(got - expected) < 1e-6


def test_snr_estimate_noise_from_quiet_frames():
    t = np.arange(0, 2.0, 1.0 / FS)
    # first second: near-silence noise; second second: sine tone
    rng = np.random.RandomState(1)
    quiet = 0.01 * rng.randn(FS)
    tone = 0.5 * np.sin(2 * np.pi * 440.0 * np.arange(0, 1.0, 1.0 / FS))
    sig = np.concatenate([quiet, tone + 0.01 * rng.randn(FS)])

    est_noise = estimate_noise_rms(sig, frame_size=2048, hop=1024, percentile=10.0)
    # 应接近 quiet 的 RMS (约 0.01)
    assert abs(est_noise - np.sqrt(np.mean(quiet**2))) < 5e-3


def test_thd_for_pure_sine_is_small():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = np.sin(2 * np.pi * 440.0 * t)
    thd = thd_percent(sig, FS, n_harmonics=6, fmin=50.0, fmax=2000.0)
    # 纯正弦的 THD 应接近 0（容差放宽到 1%）
    assert thd < 1.0


def test_thd_known_harmonics():
    t = np.arange(0, 1.0, 1.0 / FS)
    A1 = 1.0
    A2 = 0.1
    A3 = 0.05
    fund = A1 * np.sin(2 * np.pi * 300.0 * t)
    h2 = A2 * np.sin(2 * np.pi * 600.0 * t)
    h3 = A3 * np.sin(2 * np.pi * 900.0 * t)
    sig = fund + h2 + h3

    expected_thd = np.sqrt(A2**2 + A3**2) / A1 * 100.0
    got = thd_percent(sig, FS, n_harmonics=5, fmin=100.0, fmax=1000.0)
    assert abs(got - expected_thd) < 1.5


def test_band_levels_identify_dominant_band():
    t = np.arange(0, 1.0, 1.0 / FS)
    s_low = 1.0 * np.sin(2 * np.pi * 100.0 * t)
    s_mid = 0.5 * np.sin(2 * np.pi * 300.0 * t)
    s_high = 0.2 * np.sin(2 * np.pi * 1000.0 * t)
    sig = s_low + s_mid + s_high

    levels = band_levels_db(sig, FS)
    # 30-150Hz 段应当为最大
    assert levels["30-150Hz"] > levels["150-500Hz"]
    assert levels["150-500Hz"] > levels["500-5000Hz"]


def test_zero_crossing_rate_higher_for_high_freq():
    t = np.arange(0, 1.0, 1.0 / FS)
    low = np.sin(2 * np.pi * 100.0 * t)
    high = np.sin(2 * np.pi * 2000.0 * t)
    z_low = zero_crossing_rate(low)["zcr_mean"]
    z_high = zero_crossing_rate(high)["zcr_mean"]
    assert z_high > z_low


def test_spectral_shape_features_sine_around_expected_centroid():
    t = np.arange(0, 1.0, 1.0 / FS)
    f0 = 1000.0
    sig = np.sin(2 * np.pi * f0 * t)
    feats = spectral_shape_features(sig, FS)
    assert abs(feats["spectral_centroid_hz"] - f0) < 150.0
    assert feats["spectral_rolloff_hz"] > 0
    assert feats["spectral_flatness"] >= 0.0


def test_crest_factor_of_sine_close_to_3db():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = np.sin(2 * np.pi * 440.0 * t)
    cf = crest_factor_db(sig)
    assert abs(cf - 3.0103) < 0.3


def test_short_time_energy_stats_and_fluctuation_nonnegative():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = 0.1 * np.sin(2 * np.pi * 440.0 * t)
    stats = short_time_energy_stats(sig)
    assert stats["ste_mean"] >= 0.0
    assert stats["ste_std"] >= 0.0
    fluc = rms_fluctuation_db(sig)
    assert fluc >= 0.0


def test_silence_ratio_detects_half_silence():
    t = np.arange(0, 2.0, 1.0 / FS)
    sig = np.zeros_like(t)
    sig[FS:] = 0.5 * np.sin(2 * np.pi * 440.0 * np.arange(0, 1.0, 1.0 / FS))
    ratio = silence_ratio(sig, threshold_db=-40.0)
    assert 0.35 < ratio < 0.65


def test_extract_features_contains_expected_keys():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = 0.5 * np.sin(2 * np.pi * 440.0 * t)
    feats = extract_features(sig, FS)
    keys = {
        "rms_db",
        "crest_factor_db",
        "noise_rms_est",
        "snr_db_est",
        "zcr_mean",
        "ste_mean",
        "silence_ratio",
        "rms_fluctuation_db",
        "spectral_centroid_hz",
        "spectral_bandwidth_hz",
        "spectral_rolloff_hz",
        "spectral_flatness",
        "band_30-150Hz",
        "band_150-500Hz",
        "band_500-5000Hz",
    }
    assert keys.issubset(set(feats.keys()))
    assert np.isfinite(feats["rms_db"])
