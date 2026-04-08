# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/tune/profile_optimizer.py
from __future__ import annotations

from typing import Any
import numpy as np
from scipy.ndimage import uniform_filter1d
from scipy.signal import sosfilt, sosfilt_zi


# 函数 `default_agent_profile`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `normalize_agent_profile`：自动注释模板，需补充详细说明（Google 风格）。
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

    # 总增益
    out["gain_db"] = max(-30.0, min(20.0, float(profile.get("gain_db", 0.0))))

    # 压缩比
    out["compressor_ratio"] = max(
        1.0,
        min(8.0, float(profile.get("compressor_ratio", 2.0))),
    )

    # 压缩阈值
    out["compressor_threshold_db"] = max(
        -40.0,
        min(-4.0, float(profile.get("compressor_threshold_db", -18.0))),
    )

    # 低频 EQ
    out["eq_low_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_low_db", 0.0))),
    )

    # 存在感 EQ
    out["eq_presence_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_presence_db", 0.0))),
    )

    return out


# 函数 `apply_soft_compressor`：自动注释模板，需补充详细说明（Google 风格）。
def apply_soft_compressor(
    audio: np.ndarray,
    ratio: float,
    threshold_db: float,
    sr: int = 44100,
) -> np.ndarray:
    """
    基于 RMS 包络的动态压缩器。

    与传统逐样本波形塑形（waveshaper）不同，本压缩器通过以下四步
    在 dB 域平滑控制增益，避免改变波形形状、不引入谐波失真：

      1) RMS 包络检测 — 用 ~50ms 滑动窗口计算均方根包络（dB），
         窗口远大于人声基频周期（3-12ms），防止增益追踪单个波形
         周期造成调幅失真（听起来像电流声）。
         使用 scipy.ndimage.uniform_filter1d 而非 cumsum 差分，
         避免长音频下 float64 累加和过大导致灾难性抵消。

      2) dB 域增益计算 + Soft Knee —
         阈值附近 ±3dB 范围内使用二次曲线平滑过渡（soft knee），
         消除 hard knee 处增益斜率的突变（突变 → 可听到的咔嗒声）。
         超出 knee 范围后按完整压缩比线性衰减。

      3) 增益平滑（Attack 20ms / Release 200ms）—
         单极点一阶 IIR 滤波器分别处理增益下降（attack）和恢复
         （release），使增益曲线变化缓慢平滑。初始值为 0dB（不压缩），
         让压缩自然渐入，避免开头瞬态跳变。

      4) 线性增益应用 — 将 dB 域增益转回线性，逐样本乘以原始信号。

    参数:
      audio:        输入音频，任意形状（内部展平为 1D）
      ratio:        压缩比，>=1.0（1.0 = 不压缩，4.0 = 4:1 压缩）
      threshold_db: 压缩阈值（dBFS），信号 RMS 低于此值不压缩
      sr:           采样率（Hz），用于计算时间相关的窗口和时间常数

    返回:
      压缩后的音频（float64, 1D）。
    """
    arr = np.asarray(audio, dtype=np.float64).ravel()
    if arr.size == 0:
        return arr

    ratio = max(1.0, float(ratio))
    if ratio <= 1.0:
        return arr

    threshold_db = float(threshold_db)

    # --- 1) RMS 包络检测（~50ms 窗口） ---
    # 窗口长度 = sr * 0.05 ≈ 2205 样本 @44.1kHz
    # 人声基频 85-300Hz → 周期 3.3-12ms → 50ms 窗覆盖 4-15 个周期
    # 这样包络只跟踪“音量”变化，不跟踪单个波形周期
    win_len = max(1, int(sr * 0.05))
    sq = arr * arr
    # uniform_filter1d：均值滑动窗口（等价于滑动平均）
    # 优于 cumsum 差分的原因：cumsum 在长音频（>10s）时累加和达到 1e8+，
    # 相邻两个大数相减丢失有效位数（灾难性抵消），导致 rms_sq 偶发跳变
    # → 增益突变 → 可听到的 click/pop
    # mode="nearest" 使边界外样本复制边界值（比零填充更稳定）
    rms_sq = uniform_filter1d(sq, size=win_len, mode="nearest", origin=0)
    # 下限钳制防止 log10(0) = -inf
    rms_sq = np.maximum(rms_sq, 1e-24)
    # 转 dB：10*log10(均方值) = 20*log10(RMS幅值)
    env_db = 10.0 * np.log10(rms_sq)

    # --- 2) dB 域增益计算 + Soft Knee（±3 dB） ---
    # knee_width = 6dB → 阈值上下各 3dB 范围内做二次曲线平滑
    # 例如 threshold=-18dBFS 时：
    #   - env < -21dB: 完全不压缩（gain_db = 0）
    #   - -21dB < env < -15dB: 二次曲线渐变（soft knee）
    #   - env > -15dB: 完整压缩比衰减
    knee_width = 6.0  # knee 总宽度（dB）
    half_knee = knee_width / 2.0
    over_db = env_db - threshold_db  # 超出阈值的量（dB）
    # slope = 1 - 1/ratio：压缩比 4:1 → slope=0.75，即每超 1dB 衰减 0.75dB
    slope = 1.0 - 1.0 / ratio

    gain_db = np.zeros_like(over_db)
    # 拐点区以下（over_db ≤ -half_knee）：不压缩，gain_db 保持 0
    # 拐点区内：二次曲线 gain = -slope * (over + half_knee)² / (2 * knee_width)
    # 在 over_db = -half_knee 处导数为 0（与 0dB 平滑行接）
    # 在 over_db = +half_knee 处导数 = -slope（与线性压缩段平滑行接）
    in_knee = (over_db > -half_knee) & (over_db < half_knee)
    gain_db[in_knee] = -slope * (over_db[in_knee] + half_knee) ** 2 / (2.0 * knee_width)
    # 拐点区以上：标准线性压缩 gain = -over_db * slope
    above = over_db >= half_knee
    gain_db[above] = -over_db[above] * slope

    # --- 3) 增益平滑（Attack ~20ms / Release ~200ms） ---
    # 单极点一阶 IIR 低通滤波器：y[n] = y[n-1] + α * (x[n] - y[n-1])
    # α = 1 - exp(-1/N)，N 为对应时间常数的样本数
    # attack（增益下降）用较快的 α（20ms → ~882 样本 @44.1kHz）
    # release（增益恢复）用较慢的 α（200ms → ~8820 样本）
    # 这样信号变响时压缩迅速介入，变安静时压缩缓慢释放，听感自然
    attack_samples = max(1, int(sr * 0.02))
    release_samples = max(1, int(sr * 0.2))
    alpha_attack = 1.0 - np.exp(-1.0 / attack_samples)
    alpha_release = 1.0 - np.exp(-1.0 / release_samples)

    smoothed = np.empty_like(gain_db)
    # 初始值 = 0dB（不压缩），让压缩器自然渐入。
    # 如果直接 = gain_db[0]，当首帧就在压缩区时增益会瞬间跳变，产生 click。
    smoothed[0] = 0.0
    for i in range(1, len(gain_db)):
        if gain_db[i] < smoothed[i - 1]:
            # 增益在下降（信号变响 → 需要更多压缩）→ 用 attack alpha
            smoothed[i] = smoothed[i - 1] + alpha_attack * (
                gain_db[i] - smoothed[i - 1]
            )
        else:
            # 增益在恢复（信号变安静 → 减少压缩）→ 用 release alpha
            smoothed[i] = smoothed[i - 1] + alpha_release * (
                gain_db[i] - smoothed[i - 1]
            )

    # --- 4) 线性增益应用 ---
    # dB → 线性：10^(dB/20)，然后逐样本相乘
    # smoothed 全为负值或零 → gain_linear ∈ (0, 1]，只衰减不放大
    gain_linear = 10.0 ** (smoothed / 20.0)
    return arr * gain_linear


# 函数 `_low_shelf_sos`：自动注释模板，需补充详细说明（Google 风格）。
def _low_shelf_sos(freq: float, gain_db: float, sr: int) -> np.ndarray:
    """设计一个低架 (low-shelf) 二阶 IIR 滤波器，返回 sos (second-order sections) 格式。

    参考：Audio EQ Cookbook (Robert Bristow-Johnson)

    低架滤波器的特点：
      - freq 以下的频率被提升或衰减 gain_db
      - freq 以上的频率不受影响（0 dB）
      - 过渡带斜率取决于 Q 值（此处 Q≈0.707 => Butterworth 平坦过渡）

    用途：
      - gain_db > 0：增厚低频，增加温暖感（"御姐音"需要+2~4dB）
      - gain_db < 0：削减低频，减少闷沉感

    参数:
      freq: 转折频率 (Hz)，典型值 200Hz
      gain_db: 增益量 (dB)，正值提升、负值衰减
      sr: 采样率 (Hz)

    返回:
      shape=(1, 6) 的 sos 数组，可直接用于 scipy.signal.sosfilt
    """
    # A = 10^(gain_db/40) = 线性增益的平方根
    # 当 gain_db=6 时，A = 10^0.15 ≈ 1.41，对应低频提升约 6dB
    A = float(10 ** (gain_db / 40.0))
    # w0：目标频率的归一化角频率（弧度/样本）
    w0 = 2.0 * np.pi * freq / sr
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)
    # alpha 控制过渡带宽度；sqrt(2) 对应 Q≈0.707（巴特沃斯最平坦响应）
    alpha = sin_w0 / 2.0 * np.sqrt(2.0)

    # 以下系数公式来自 Audio EQ Cookbook 的 lowShelf 部分
    b0 = A * ((A + 1) - (A - 1) * cos_w0 + 2.0 * np.sqrt(A) * alpha)
    b1 = 2.0 * A * ((A - 1) - (A + 1) * cos_w0)
    b2 = A * ((A + 1) - (A - 1) * cos_w0 - 2.0 * np.sqrt(A) * alpha)
    a0 = (A + 1) + (A - 1) * cos_w0 + 2.0 * np.sqrt(A) * alpha
    a1 = -2.0 * ((A - 1) + (A + 1) * cos_w0)
    a2 = (A + 1) + (A - 1) * cos_w0 - 2.0 * np.sqrt(A) * alpha

    # 归一化：所有系数除以 a0，使 a[0]=1.0（标准 sos 格式）
    sos = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])
    return sos


# 函数 `_presence_peak_sos`：自动注释模板，需补充详细说明（Google 风格）。
def _presence_peak_sos(freq: float, gain_db: float, q: float, sr: int) -> np.ndarray:
    """设计一个 peaking EQ（钟形/参量 EQ）二阶滤波器，返回 sos 格式。

    参考：Audio EQ Cookbook (Robert Bristow-Johnson)

    Peaking EQ 的特点：
      - 以 freq 为中心频率，在一个由 Q 控制宽度的频带内提升/衰减 gain_db
      - 远离中心频率的部分不受影响（0 dB）
      - Q 越大，影响的频带越窄（更精确、更"尖"）

    用途：
      - freq=3500Hz, Q=1.0：增强人声 presence（存在感/贴耳感），
        让气声细节更清晰（"空灵音"需要 +2~3dB，"磁性音"需要 -1~0dB）

    参数:
      freq: 中心频率 (Hz)，典型值 3500Hz（人声 sibilance/presence 区域）
      gain_db: 增益量 (dB)
      q: 品质因数，Q=1.0 时带宽约 1.4 倍频程
      sr: 采样率 (Hz)

    返回:
      shape=(1, 6) 的 sos 数组
    """
    A = float(10 ** (gain_db / 40.0))
    w0 = 2.0 * np.pi * freq / sr
    cos_w0 = np.cos(w0)
    sin_w0 = np.sin(w0)
    # alpha = sin(w0) / (2*Q)：Q 越大 alpha 越小，频带越窄
    alpha = sin_w0 / (2.0 * q)

    # 峰值均衡器系数（Audio EQ Cookbook 公式）
    b0 = 1.0 + alpha * A
    b1 = -2.0 * cos_w0
    b2 = 1.0 - alpha * A
    a0 = 1.0 + alpha / A
    a1 = -2.0 * cos_w0
    a2 = 1.0 - alpha / A

    sos = np.array([[b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0]])
    return sos


# 函数 `_apply_eq`：自动注释模板，需补充详细说明（Google 风格）。
def _apply_eq(
    audio: np.ndarray,
    eq_low_db: float,
    eq_presence_db: float,
    sr: int = 44100,
) -> np.ndarray:
    """对音频应用两段参量 EQ（low-shelf 200Hz + presence peak 3.5kHz）。

    当某段 gain 为 0 dB 时跳过该段滤波，避免无意义计算。
    使用 sosfilt_zi 初始化滤波器状态，消除开头的瞬态杂音。
    """
    out = np.asarray(audio, dtype=np.float64)

    # ---- 第一段：Low Shelf @ 200Hz ----
    # 控制低频厚度 / 温暖感。正值 → 声音更浑厚；负值 → 更清亮
    # abs < 0.01 dB 视为无效调整，跳过以节省计算
    if abs(eq_low_db) > 0.01:
        sos_low = _low_shelf_sos(200.0, eq_low_db, sr)
        # sosfilt_zi：计算滤波器的稳态初始条件
        # 将 zi 按输入首样本缩放，使滤波器从"已稳定"状态开始
        # 如果不做这一步，滤波器内部状态全为 0，输出前几十个样本会有
        # 从 0 过渡到正常值的瞬态过程 → 产生可听到的 click/pop
        zi = sosfilt_zi(sos_low) * out[0] if out.size > 0 else None
        if zi is not None:
            out, _ = sosfilt(sos_low, out, zi=zi)
        else:
            out = sosfilt(sos_low, out)

    # ---- 第二段：Presence Peak @ 3500Hz, Q=1.0 ----
    # 控制存在感 / 贴耳感 / 气声细节
    # 3500Hz 是人声 presence 区域的核心频率
    if abs(eq_presence_db) > 0.01:
        sos_pres = _presence_peak_sos(3500.0, eq_presence_db, 1.0, sr)
        # 同样使用 sosfilt_zi 消除瞬态
        zi = sosfilt_zi(sos_pres) * out[0] if out.size > 0 else None
        if zi is not None:
            out, _ = sosfilt(sos_pres, out, zi=zi)
        else:
            out = sosfilt(sos_pres, out)

    return out


# 函数 `apply_agent_profile`：自动注释模板，需补充详细说明（Google 风格）。
def apply_agent_profile(
    audio: np.ndarray,
    profile: dict[str, float],
    sr: int = 44100,
) -> np.ndarray:
    """
    将 Agent profile 应用于音频（增益 + EQ + 压缩 + 峰值保护）。

    执行顺序：
      1) 线性增益
      2) 频段 EQ（low-shelf 200Hz + presence peak 3.5kHz）
      3) 软压缩
      4) 峰值保护（硬限幅到 0.98）


    参数:
      audio: 输入音频
      profile: 调整参数
      sr: 采样率（默认 44100）

    返回:
      调整后音频（float64）。
    """
    arr = np.asarray(audio, dtype=np.float64)

    # ── 第 1 步：线性增益 ──
    # 直接缩放音频幅度。+6dB ≈ 音量翻倍，-6dB ≈ 音量减半
    gain_db = float(profile.get("gain_db", 0.0))
    gain_linear = float(10 ** (gain_db / 20.0))
    out = arr * gain_linear

    # ── 第 2 步：两段参量 EQ ──
    # 低架滤波 200Hz：控制低频温暖度
    # 存在感峰值 3500Hz：控制人声存在感
    eq_low = float(profile.get("eq_low_db", 0.0))
    eq_pres = float(profile.get("eq_presence_db", 0.0))
    out = _apply_eq(out, eq_low, eq_pres, sr)

    # ── 第 3 步：软压缩 ──
    # 减小动态范围，让安静部分更清晰、响亮部分不过载
    # ratio=4:1 意味着超过阈值的每 4dB 只保留 1dB
    comp_ratio = float(profile.get("compressor_ratio", 2.0))
    comp_threshold = float(profile.get("compressor_threshold_db", -18.0))
    out = apply_soft_compressor(out, comp_ratio, comp_threshold, sr=sr)

    # ── 第 4 步：峰值保护（硬限幅） ──
    # 将绝对峰值限制在 0.98（≈-0.18 dBFS）
    # 留出 0.02 余量防止后续转换为 int16 时溢出
    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 0.98:
        out = out / peak * 0.98

    return out


# 函数 `_adaptive_gain_factor`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `_detect_gain_oscillation`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `step_agent_profile`：自动注释模板，需补充详细说明（Google 风格）。
def step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    history: list[dict[str, Any]] | None = None,
    eq_target: dict[str, float] | None = None,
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

    # =========================
    # C) 频段驱动：调 EQ
    # =========================
    if eq_target and isinstance(eq_target, dict):
        bands = features.get("bands")
        if isinstance(bands, dict) and bands:
            band_low = bands.get("30-150Hz")
            band_mid = bands.get("150-500Hz")
            band_high = bands.get("500-5000Hz")

            target_eq_low = float(eq_target.get("eq_low_db", 0.0))
            target_eq_pres = float(eq_target.get("eq_presence_db", 0.0))

            # 低频：当前 low-mid balance 与目标差 → 驱动 eq_low_db
            if band_low is not None and band_mid is not None:
                current_low_balance = float(band_low) - float(band_mid)
                low_err = target_eq_low - current_low_balance
                if abs(low_err) > 0.5:
                    eq_low_step = max(-1.0, min(1.0, low_err * 0.3))
                    next_profile["eq_low_db"] = (
                        float(next_profile.get("eq_low_db", 0.0)) + eq_low_step
                    )

            # 高频：当前 high-mid balance 与目标差 → 驱动 eq_presence_db
            if band_high is not None and band_mid is not None:
                current_high_balance = float(band_high) - float(band_mid)
                high_err = target_eq_pres - current_high_balance
                if abs(high_err) > 0.5:
                    eq_pres_step = max(-1.0, min(1.0, high_err * 0.3))
                    next_profile["eq_presence_db"] = (
                        float(next_profile.get("eq_presence_db", 0.0)) + eq_pres_step
                    )

    # 最终统一钳制，确保输出合法
    return normalize_agent_profile(next_profile)
