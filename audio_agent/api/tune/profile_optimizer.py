from __future__ import annotations

from typing import Any
import numpy as np


def default_agent_profile() -> dict[str, float]:
    """
    返回调音 Agent 的默认参数配置。

    这些参数是“可解释 + 可控”的最小集合：
      - gain_db: 总增益（dB）
      - compressor_ratio: 压缩比
      - compressor_threshold_db: 压缩阈值（dBFS）
      - eq_low_db: 低频增益（dB）
      - eq_presence_db: 存在感频段增益（dB）

    返回:
      dict[str, float]: 默认 profile。
    """
    return {
        "gain_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
    }


def normalize_agent_profile(profile: dict[str, Any]) -> dict[str, float]:
    """
    将任意输入 profile 归一化到合法范围，并保证字段完整。

    设计目的：
      1) 防止 LLM/前端输入越界导致音频爆音或异常；
      2) 保证后续流程始终能读到完整字段（有默认值）；
      3) 统一数值类型为 float，减少后续分支复杂度。

    字段约束：
      - gain_db: [-30, 20]
      - compressor_ratio: [1, 8]
      - compressor_threshold_db: [-40, -4]
      - eq_low_db: [-6, 6]
      - eq_presence_db: [-6, 6]

    参数:
      profile: 原始 profile（可能缺字段、字符串、非法值等）。

    返回:
      归一化后的 profile（全部 float）。
    """
    # 先构造默认模板，确保字段齐全
    out = default_agent_profile()

    # gain
    out["gain_db"] = max(-30.0, min(20.0, float(profile.get("gain_db", 0.0))))

    # compressor ratio
    out["compressor_ratio"] = max(
        1.0,
        min(8.0, float(profile.get("compressor_ratio", 2.0))),
    )

    # compressor threshold
    out["compressor_threshold_db"] = max(
        -40.0,
        min(-4.0, float(profile.get("compressor_threshold_db", -18.0))),
    )

    # EQ low
    out["eq_low_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_low_db", 0.0))),
    )

    # EQ presence
    out["eq_presence_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_presence_db", 0.0))),
    )

    return out


def apply_soft_compressor(
    audio: np.ndarray,
    ratio: float,
    threshold_db: float,
) -> np.ndarray:
    """
    对音频应用软压缩（soft knee 的简化近似）。

    数学思路：
      - 将阈值 dB 转线性幅值 threshold
      - |x| <= threshold 不变
      - |x| > threshold 的“超出量 delta”按 ratio 压缩：
          compressed = threshold + delta / ratio

    参数:
      audio: 输入音频（任意形状，内部按 numpy 广播处理）
      ratio: 压缩比，最小会被钳制到 1.0（1.0 等价不压缩）
      threshold_db: 阈值（dBFS）

    返回:
      压缩后的音频（float64）。
    """
    arr = np.asarray(audio, dtype=np.float64)

    # 压缩比最小为 1，避免除零或反向放大
    ratio = max(1.0, float(ratio))

    # dBFS 转线性
    threshold = float(10 ** (threshold_db / 20.0))

    abs_arr = np.abs(arr)
    over = abs_arr > threshold

    # 没有超过阈值的样本，直接返回
    if not np.any(over):
        return arr

    # 超阈值样本执行压缩
    sign = np.sign(arr[over])
    delta = abs_arr[over] - threshold
    compressed = threshold + (delta / ratio)

    out = arr.copy()
    out[over] = sign * compressed
    return out


def apply_agent_profile(
    audio: np.ndarray,
    profile: dict[str, float],
) -> np.ndarray:
    """
    将 Agent profile 应用于音频（增益 + 压缩 + 峰值保护）。

    执行顺序：
      1) 线性增益
      2) 软压缩
      3) 峰值保护（硬限幅到 0.98）

    注意：
      这里没有实现真实频段 EQ（eq_low_db / eq_presence_db 仅在评分/策略层体现），
      这是当前版本的简化处理，重点在“稳定可控的响度与动态调整”。

    参数:
      audio: 输入音频
      profile: 调整参数

    返回:
      调整后音频（float64）。
    """
    arr = np.asarray(audio, dtype=np.float64)

    # 1) 增益
    gain_db = float(profile.get("gain_db", 0.0))
    gain_linear = float(10 ** (gain_db / 20.0))
    out = arr * gain_linear

    # 2) 压缩
    comp_ratio = float(profile.get("compressor_ratio", 2.0))
    comp_threshold = float(profile.get("compressor_threshold_db", -18.0))
    out = apply_soft_compressor(out, comp_ratio, comp_threshold)

    # 3) 峰值保护，避免削波
    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 0.98:
        out = out / peak * 0.98

    return out


def _adaptive_gain_factor(abs_err: float) -> float:
    """
    根据响度绝对误差决定增益步长缩放系数（自适应步长核心）。

    误差越大，步长系数越大，以加速收敛；
    误差越小，步长系数越小，以减少抖动。

    参数:
      abs_err: |target_center_db - current_rms_db|

    返回:
      步长系数（0~1 区间内的经验值）。
    """
    if abs_err >= 12.0:
        return 1.0
    if abs_err >= 6.0:
        return 0.8
    if abs_err >= 3.0:
        return 0.6
    if abs_err >= 1.5:
        return 0.45
    return 0.3


def _detect_gain_oscillation(
    history: list[dict[str, Any]] | None,
    current_gain: float,
    predicted_next_gain: float,
) -> bool:
    """
    检测 gain 是否出现“方向反转型振荡”。

    判定逻辑：
      - 至少需要两步历史 gain；
      - 计算上一段变化 d_prev = prev - prev_prev
      - 计算当前预测变化 d_now = predicted_next - current
      - 若 d_prev 与 d_now 符号相反，则认为有振荡风险。

    参数:
      history: 历史迭代记录（每项中可包含 profile.gain_db）
      current_gain: 当前 gain
      predicted_next_gain: 本轮预估下一步 gain

    返回:
      True 表示检测到振荡风险。
    """
    if not history or len(history) < 2:
        return False

    try:
        prev_gain = float(history[-1].get("profile", {}).get("gain_db", current_gain))
        prev_prev_gain = float(history[-2].get("profile", {}).get("gain_db", prev_gain))
    except Exception:
        return False

    d_prev = prev_gain - prev_prev_gain
    d_now = predicted_next_gain - current_gain

    # 若任一变化几乎为 0，不判为振荡
    if abs(d_prev) < 1e-9 or abs(d_now) < 1e-9:
        return False

    # 方向反转
    return (d_prev > 0 and d_now < 0) or (d_prev < 0 and d_now > 0)


def step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    history: list[dict[str, Any]] | None = None,
) -> dict[str, float]:
    """
    数值法 profile 单步更新（带自适应步长 + 振荡抑制）。

    主要调节策略：
      A. 基于 avg_rms_db 调 gain：
         - err = target - rms
         - 大误差快走，小误差慢走（自适应）
         - 检测振荡时再缩步
      B. 基于 dynamic_span_db 调压缩器：
         - dynamic 过大：提高 ratio，降低 threshold（更强压缩）
         - dynamic 过小：降低 ratio（释放压缩）

    参数:
      profile: 当前 profile
      features: 当前特征（含 avg_rms_db / dynamic_span_db）
      target_center_db: 目标响度中心
      history: 历史迭代信息（用于振荡检测）

    返回:
      下一步 profile（已 normalize）。
    """
    next_profile = dict(profile)

    # =========================
    # A) 响度驱动：调 gain
    # =========================
    rms_db = features.get("avg_rms_db")
    if rms_db is not None:
        err = float(target_center_db) - float(rms_db)
        abs_err = abs(err)

        # 基础比例步长
        base_step = err * 0.8

        # 自适应缩放
        adaptive_factor = _adaptive_gain_factor(abs_err)
        gain_step = base_step * adaptive_factor

        # 误差区间对应的硬上限，避免单步过猛
        max_step = 3.0 if abs_err >= 6.0 else (2.0 if abs_err >= 2.0 else 1.0)
        gain_step = max(-max_step, min(max_step, gain_step))

        current_gain = float(next_profile.get("gain_db", 0.0))
        predicted_gain = current_gain + gain_step

        # 振荡抑制：方向反转时进一步缩步
        if _detect_gain_oscillation(history, current_gain, predicted_gain):
            gain_step *= 0.5

        # 接近目标时再缩步，减少末段抖动
        if abs_err <= 1.0:
            gain_step *= 0.5

        next_profile["gain_db"] = current_gain + gain_step

    # =========================
    # B) 动态驱动：调压缩器
    # =========================
    dynamic_span = features.get("dynamic_span_db")
    if dynamic_span is not None:
        dynamic_span = float(dynamic_span)

        # 动态过大：增强压缩
        if dynamic_span > 18.0:
            span_over = dynamic_span - 18.0

            # 超出越多，步子越大
            ratio_step = 0.2 if span_over < 4.0 else (0.35 if span_over < 10.0 else 0.5)
            th_step = 0.6 if span_over < 4.0 else (0.9 if span_over < 10.0 else 1.2)

            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) + ratio_step
            )
            next_profile["compressor_threshold_db"] = (
                float(next_profile.get("compressor_threshold_db", -18.0)) - th_step
            )

        # 动态过小：减弱压缩
        elif dynamic_span < 8.0:
            span_gap = 8.0 - dynamic_span
            ratio_step = 0.12 if span_gap < 3.0 else 0.2
            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) - ratio_step
            )

    # 最终统一钳制，确保输出合法
    return normalize_agent_profile(next_profile)
