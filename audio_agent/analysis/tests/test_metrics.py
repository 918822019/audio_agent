import numpy as np
from audio_agent.analysis import (
    snr_db,
    thd_percent,
    band_levels_db,
    estimate_noise_rms,
    frequency_response_deviation_db,
    stereo_consistency,
    hum_components_db,
    noise_floor_dbfs,
    clipping_events,
    zero_crossing_rate,
    spectral_shape_features,
    spectral_flux,
    harmonic_ratio,
    autocorr_pitch_confidence,
    clipping_ratio,
    dc_offset,
    envelope_attack_release,
    dynamic_range_percentile_db,
    spectral_contrast,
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
    rng = np.random.RandomState(1)
    quiet = 0.01 * rng.randn(FS)
    tone = 0.5 * np.sin(2 * np.pi * 440.0 * np.arange(0, 1.0, 1.0 / FS))
    sig = np.concatenate([quiet, tone + 0.01 * rng.randn(FS)])

    est_noise = estimate_noise_rms(sig, frame_size=2048, hop=1024, percentile=10.0)
    assert abs(est_noise - np.sqrt(np.mean(quiet**2))) < 5e-3


def test_thd_for_pure_sine_is_small():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = np.sin(2 * np.pi * 440.0 * t)
    thd = thd_percent(sig, FS, n_harmonics=6, fmin=50.0, fmax=2000.0)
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
    assert levels["30-150Hz"] > levels["150-500Hz"]
    assert levels["150-500Hz"] > levels["500-5000Hz"]


def test_frequency_response_deviation_returns_nonnegative_stats():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = np.sin(2 * np.pi * 1000.0 * t)
    fr = frequency_response_deviation_db(sig, FS)
    assert fr["fr_dev_db_mean"] >= 0.0
    assert fr["fr_dev_db_p95"] >= fr["fr_dev_db_mean"]
    assert fr["fr_dev_db_max"] >= fr["fr_dev_db_p95"]


def test_stereo_consistency_basic():
    t = np.arange(0, 1.0, 1.0 / FS)
    l = np.sin(2 * np.pi * 440.0 * t)
    r = np.sin(2 * np.pi * 440.0 * t)
    x = np.stack([l, r], axis=1)
    st = stereo_consistency(x, FS)
    assert abs(st["lr_level_diff_db"]) < 0.5
    assert st["lr_corr"] > 0.9


def test_hum_components_detects_50hz():
    t = np.arange(0, 1.0, 1.0 / FS)
    hum = 0.1 * np.sin(2 * np.pi * 50.0 * t)
    hm = hum_components_db(hum, FS, mains_freq=50.0, n_harmonics=3)
    assert "hum_50hz_db" in hm
    assert hm["hum_50hz_db"] > hm["hum_total_db"] - 3.5


def test_noise_floor_returns_finite_values():
    rng = np.random.RandomState(3)
    x = 0.01 * rng.randn(FS)
    nf = noise_floor_dbfs(x)
    assert np.isfinite(nf["noise_floor_dbfs"])
    assert np.isfinite(nf["noise_floor_a_weighted_dbfs"])


def test_clipping_events_counts_runs():
    x = np.array(
        [0.0, 1.0, 1.0, 0.5, -1.0, -1.0, -1.0, 0.0],
        dtype=np.float64,
    )
    ce = clipping_events(x, clip_threshold=0.999, min_event_len=2, samplerate=8.0)
    assert ce["clip_event_count"] == 2.0
    assert ce["clip_event_rate_per_s"] > 0.0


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


def test_spectral_flux_higher_for_am_signal_than_stationary_tone():
    t = np.arange(0, 1.0, 1.0 / FS)
    stationary = np.sin(2 * np.pi * 440.0 * t)
    am = (0.5 + 0.5 * np.sin(2 * np.pi * 6.0 * t)) * np.sin(2 * np.pi * 440.0 * t)
    fx_s = spectral_flux(stationary, FS)["spectral_flux_mean"]
    fx_a = spectral_flux(am, FS)["spectral_flux_mean"]
    assert fx_a >= fx_s


def test_harmonic_ratio_higher_for_tone_than_noise():
    t = np.arange(0, 1.0, 1.0 / FS)
    tone = np.sin(2 * np.pi * 220.0 * t)
    rng = np.random.RandomState(2)
    noise = rng.randn(t.size) * 0.3
    hr_t = harmonic_ratio(tone, FS)["harmonic_ratio_mean"]
    hr_n = harmonic_ratio(noise, FS)["harmonic_ratio_mean"]
    assert hr_t > hr_n


def test_autocorr_pitch_confidence_for_tone_is_reasonable():
    t = np.arange(0, 1.0, 1.0 / FS)
    tone = np.sin(2 * np.pi * 220.0 * t)
    conf = autocorr_pitch_confidence(tone, FS)["pitch_confidence_mean"]
    assert 0.2 <= conf <= 1.0


def test_clipping_ratio_and_dc_offset():
    x = np.array([0.0, 1.0, -1.0, 0.9995, -0.9995, 0.1], dtype=np.float64)
    cr = clipping_ratio(x, clip_threshold=0.999)
    dc = dc_offset(x + 0.2)
    assert cr > 0.0
    assert abs(dc - 0.2) < 1e-12


def test_envelope_attack_release_and_dynamic_range_percentile():
    t = np.arange(0, 2.0, 1.0 / FS)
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


def test_spectral_contrast_nonnegative():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = np.sin(2 * np.pi * 440.0 * t)
    sc = spectral_contrast(sig, FS)
    assert sc["spectral_contrast_mean_db"] >= 0.0


def test_extract_features_contains_expected_keys():
    t = np.arange(0, 1.0, 1.0 / FS)
    sig = 0.5 * np.sin(2 * np.pi * 440.0 * t)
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
