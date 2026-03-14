import numpy as np

from audio_agent.api.tune import profile_optimizer as po


def test_normalize_agent_profile_clamps_bounds():
    p = po.normalize_agent_profile(
        {
            "gain_db": 999,
            "compressor_ratio": -5,
            "compressor_threshold_db": -100,
            "eq_low_db": 99,
            "eq_presence_db": -99,
        }
    )
    assert p["gain_db"] == 20.0
    assert p["compressor_ratio"] == 1.0
    assert p["compressor_threshold_db"] == -40.0
    assert p["eq_low_db"] == 6.0
    assert p["eq_presence_db"] == -6.0


def test_apply_soft_compressor_reduces_over_threshold():
    x = np.array([0.05, 0.2, 0.8], dtype=np.float64)
    out = po.apply_soft_compressor(x, ratio=4.0, threshold_db=-20.0)  # threshold ~= 0.1
    assert out.shape == x.shape
    assert abs(out[0] - x[0]) < 1e-12
    assert out[1] < x[1]
    assert out[2] < x[2]


def test_apply_agent_profile_has_peak_protection():
    x = np.ones(1000, dtype=np.float64) * 0.95
    out = po.apply_agent_profile(
        x,
        {
            "gain_db": 12.0,
            "compressor_ratio": 1.0,
            "compressor_threshold_db": 0.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
    )
    assert np.max(np.abs(out)) <= 0.98 + 1e-9


def test_step_agent_profile_respects_step_and_clamps():
    profile = {
        "gain_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
    }
    features = {"avg_rms_db": -80.0, "dynamic_span_db": 30.0}
    nxt = po.step_agent_profile(profile, features, target_center_db=-47.0)

    # gain step 上限为 +3dB
    assert abs(nxt["gain_db"] - 3.0) < 1e-9
    # dynamic 大，压缩比应增加，阈值应更低
    assert nxt["compressor_ratio"] > profile["compressor_ratio"]
    assert nxt["compressor_threshold_db"] < profile["compressor_threshold_db"]

    # 再测低 dynamic 的分支
    features2 = {"avg_rms_db": -47.0, "dynamic_span_db": 2.0}
    nxt2 = po.step_agent_profile(profile, features2, target_center_db=-47.0)
    assert nxt2["compressor_ratio"] < profile["compressor_ratio"]
    # normalize 后仍在合法范围
    assert 1.0 <= nxt2["compressor_ratio"] <= 8.0
