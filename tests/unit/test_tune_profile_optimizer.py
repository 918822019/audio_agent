# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tune_profile_optimizer.py
import numpy as np

from audio_agent.api.tune import profile_optimizer as po


# 函数 `test_normalize_agent_profile_clamps_bounds`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `test_apply_soft_compressor_reduces_over_threshold`：自动注释模板，需补充详细说明（Google 风格）。
def test_apply_soft_compressor_reduces_over_threshold():
    sr = 44100
    n = sr  # 1 秒音频
    # 较大的稳定信号（约 0.8 幅度，明显高于 -20 dBFS 阈值）
    loud = np.ones(n, dtype=np.float64) * 0.8
    out = po.apply_soft_compressor(loud, ratio=4.0, threshold_db=-20.0, sr=sr)
    assert out.shape == loud.shape
    # 压缩器完成渐入后（跳过前 100ms），稳态输出应明显下降。
    startup = int(sr * 0.1)  # 跳过前 100ms 渐入阶段
    assert np.max(np.abs(out[startup:])) < np.max(np.abs(loud))

    # 阈值以下的安静信号应基本保持不变
    quiet = np.ones(n, dtype=np.float64) * 0.05
    out_q = po.apply_soft_compressor(quiet, ratio=4.0, threshold_db=-20.0, sr=sr)
    np.testing.assert_allclose(out_q, quiet, atol=1e-10)

    # ratio=1 应等价于不压缩
    out_r1 = po.apply_soft_compressor(loud, ratio=1.0, threshold_db=-20.0, sr=sr)
    np.testing.assert_allclose(out_r1, loud, atol=1e-10)


# 函数 `test_apply_agent_profile_has_peak_protection`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `test_step_agent_profile_respects_step_and_clamps`：自动注释模板，需补充详细说明（Google 风格）。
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

    # 大误差场景，仍需向目标方向走，且受上限保护
    assert nxt["gain_db"] > profile["gain_db"]
    assert nxt["gain_db"] <= 3.0 + 1e-9
    # dynamic 大，压缩比应增加，阈值应更低
    assert nxt["compressor_ratio"] > profile["compressor_ratio"]
    assert nxt["compressor_threshold_db"] < profile["compressor_threshold_db"]

    # 再测低 dynamic 的分支
    features2 = {"avg_rms_db": -47.0, "dynamic_span_db": 2.0}
    nxt2 = po.step_agent_profile(profile, features2, target_center_db=-47.0)
    assert nxt2["compressor_ratio"] < profile["compressor_ratio"]
    # normalize 后仍在合法范围
    assert 1.0 <= nxt2["compressor_ratio"] <= 8.0


# 函数 `test_apply_eq_presence_boosts_high_freq`：自动注释模板，需补充详细说明（Google 风格）。
def test_apply_eq_presence_boosts_high_freq():
    """eq_presence_db > 0 时，3.5kHz 附近的能量应增加。"""
    sr = 44100
    duration = 0.5
    t = np.linspace(0, duration, int(sr * duration), endpoint=False)
    # 生成 3500 Hz 正弦波（presence 频段中心）
    signal = np.sin(2 * np.pi * 3500 * t) * 0.3

    profile_boost = {
        "gain_db": 0.0,
        "compressor_ratio": 1.0,
        "compressor_threshold_db": -4.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 6.0,
    }
    out = po.apply_agent_profile(signal, profile_boost, sr=sr)
    # 提升后 RMS 应大于原始
    assert np.sqrt(np.mean(out**2)) > np.sqrt(np.mean(signal**2))


# 函数 `test_apply_eq_low_shelf_boosts_low_freq`：自动注释模板，需补充详细说明（Google 风格）。
def test_apply_eq_low_shelf_boosts_low_freq():
    """eq_low_db > 0 时，200 Hz 以下能量应增加。"""
    sr = 44100
    duration = 0.5
    t = np.linspace(0, duration, int(sr * duration), endpoint=False)
    # 100 Hz 正弦波
    signal = np.sin(2 * np.pi * 100 * t) * 0.3

    profile_boost = {
        "gain_db": 0.0,
        "compressor_ratio": 1.0,
        "compressor_threshold_db": -4.0,
        "eq_low_db": 6.0,
        "eq_presence_db": 0.0,
    }
    out = po.apply_agent_profile(signal, profile_boost, sr=sr)
    assert np.sqrt(np.mean(out**2)) > np.sqrt(np.mean(signal**2))


# 函数 `test_apply_eq_zero_gain_is_passthrough`：自动注释模板，需补充详细说明（Google 风格）。
def test_apply_eq_zero_gain_is_passthrough():
    """eq gain 都为 0 时，输出应与无 EQ 时一致。"""
    sr = 44100
    t = np.linspace(0, 0.1, int(sr * 0.1), endpoint=False)
    signal = np.sin(2 * np.pi * 1000 * t) * 0.3

    profile = {
        "gain_db": 0.0,
        "compressor_ratio": 1.0,
        "compressor_threshold_db": -4.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
    }
    out = po.apply_agent_profile(signal, profile, sr=sr)
    np.testing.assert_allclose(out, signal, atol=1e-10)


# 函数 `test_step_agent_profile_adaptive_small_error_smaller_step`：自动注释模板，需补充详细说明（Google 风格）。
def test_step_agent_profile_adaptive_small_error_smaller_step():
    profile = {
        "gain_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
    }

    large_err = {"avg_rms_db": -60.0, "dynamic_span_db": 10.0}  # err = +13
    small_err = {"avg_rms_db": -48.0, "dynamic_span_db": 10.0}  # err = +1

    nxt_large = po.step_agent_profile(profile, large_err, target_center_db=-47.0)
    nxt_small = po.step_agent_profile(profile, small_err, target_center_db=-47.0)

    step_large = nxt_large["gain_db"] - profile["gain_db"]
    step_small = nxt_small["gain_db"] - profile["gain_db"]

    assert step_large > step_small
    assert step_small >= 0.0


# 函数 `test_step_agent_profile_oscillation_suppression_with_history`：自动注释模板，需补充详细说明（Google 风格）。
def test_step_agent_profile_oscillation_suppression_with_history():
    profile = {
        "gain_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
    }
    features = {"avg_rms_db": -45.5, "dynamic_span_db": 10.0}  # err = -1.5，倾向减gain

    # 构造历史：上一步刚从 -0.8 回到 0.0（方向反转风险）
    history = [
        {"profile": {"gain_db": -0.8}},
        {"profile": {"gain_db": 0.0}},
    ]

    nxt_no_hist = po.step_agent_profile(
        profile, features, target_center_db=-47.0, history=None
    )
    nxt_with_hist = po.step_agent_profile(
        profile, features, target_center_db=-47.0, history=history
    )

    step_no_hist = abs(nxt_no_hist["gain_db"] - profile["gain_db"])
    step_with_hist = abs(nxt_with_hist["gain_db"] - profile["gain_db"])

    # 有振荡历史时应缩步
    assert step_with_hist <= step_no_hist + 1e-12
