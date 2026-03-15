import numpy as np
import audio_agent.analysis as ana


def test_analysis_exports_extended_functions_exist():
    for name in [
        "yin_f0",
        "f0_stats",
        "voice_activity_ratio",
        "wpm_from_transcript",
        "wpm_estimate",
        "pitch_change_rate",
    ]:
        assert hasattr(ana, name), f"missing export: {name}"


def test_extended_functions_basic_run():
    sr = 16000
    t = np.arange(0, 1.0, 1.0 / sr)
    sig = 0.2 * np.sin(2 * np.pi * 220.0 * t)

    times, f0s = ana.yin_f0(sig, samplerate=sr, fmin=80, fmax=400)
    assert len(times) == len(f0s)
    st = ana.f0_stats(f0s)
    assert "mean" in st and "median" in st and "valid_ratio" in st

    vad = ana.voice_activity_ratio(sig)
    assert 0.0 <= vad <= 1.0

    wpm = ana.wpm_estimate(sig, samplerate=sr, transcript="hello world")
    assert wpm >= 0.0

    hop_seconds = 512 / sr
    pcr = ana.pitch_change_rate(f0s, hop_seconds=hop_seconds)
    assert pcr >= 0.0
