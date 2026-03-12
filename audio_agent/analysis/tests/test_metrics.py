import numpy as np
from audio_agent.analysis import snr_db, thd_percent, band_levels_db, estimate_noise_rms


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
