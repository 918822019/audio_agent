# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dynamics.py
"""动态范围与电平测量工具。

本模块提供音频分析中最常见的三类电平量：
1) RMS 电平（rms_db）
2) 峰值电平（peak_db）
3) 简易动态范围（dynamic_range_db = peak - rms）

约定：
- 输入样本为线性幅值（通常 float PCM）；
- 以 ref=1.0 作为 dBFS 参考（可按需求改成其他参考值）；
- 多通道输入时默认通道平均后再计算。
"""

import numpy as np


# 函数 `rms_db`：自动注释模板，需补充详细说明（Google 风格）。
def rms_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """计算 RMS 电平（dB）。

    Args:
        signal:
            输入信号，支持 1-D / 2-D。
            若 2-D（多通道），先按时间维通道平均转单声道。
        ref:
            dB 参考值，默认 1.0（dBFS 语义）。

    Returns:
        RMS dB 值。
        当 RMS <= 0 时返回 -inf。
    """
    # 转 float64 以提升数值稳定性。
    x = np.asarray(signal, dtype=np.float64)

    # 多通道混音到单声道。
    if x.ndim > 1:
        x = np.mean(x, axis=1)

    # 均方根。
    rms = np.sqrt(np.mean(x**2))

    # 零信号保护。
    if rms <= 0:
        return -np.inf

    return 20.0 * np.log10(rms / ref)


# 函数 `peak_db`：自动注释模板，需补充详细说明（Google 风格）。
def peak_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """计算峰值电平（dB）。

    Args:
        signal:
            输入信号，支持 1-D / 2-D。
        ref:
            dB 参考值，默认 1.0。

    Returns:
        峰值 dB。
        当峰值 <= 0 时返回 -inf。
    """
    x = np.asarray(signal, dtype=np.float64)

    # 绝对值最大样本。
    peak = np.max(np.abs(x))

    # 零信号保护。
    if peak <= 0:
        return -np.inf

    return 20.0 * np.log10(peak / ref)


# 函数 `dynamic_range_db`：自动注释模板，需补充详细说明（Google 风格）。
def dynamic_range_db(signal: np.ndarray, ref: float = 1.0) -> float:
    """估计简易动态范围（peak - rms）。

    这是一个快速工程指标，不是严格广播/测量标准中的动态范围定义。
    适用于粗略评估“峰值相对平均能量”的差距。

    Args:
        signal: 输入音频信号。
        ref: dB 参考值。

    Returns:
        动态范围 dB。
        若峰值或 RMS 不可用（-inf），返回 0.0。
    """
    p = peak_db(signal, ref=ref)
    r = rms_db(signal, ref=ref)

    # 如果信号全零等情况导致无效值，返回 0。
    if np.isneginf(p) or np.isneginf(r):
        return 0.0

    return p - r
