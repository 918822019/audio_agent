# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/constraints/checks.py
from __future__ import annotations

from typing import Any

import numpy as np


def check_output_safety(
    audio: np.ndarray,
    output_headroom_db: float,
) -> tuple[bool, list[str]]:
    """执行 `check_output_safety` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        audio (Any): 参数说明。
        output_headroom_db (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    issues: list[str] = []

    max_amplitude = np.abs(audio).max()
    if max_amplitude > 1.0:
        issues.append(
            "CRITICAL: Clipping detected! " f"Max amplitude {max_amplitude:.4f} > 1.0"
        )

    headroom_db = 20 * np.log10(max_amplitude + 1e-8) if max_amplitude > 0 else -np.inf
    if headroom_db > output_headroom_db:
        issues.append(
            "CRITICAL: Insufficient headroom. "
            f"{headroom_db:.2f}dB > {output_headroom_db}dB"
        )

    if np.max(np.abs(audio)) < 0.01:
        issues.append("WARNING: Audio very quiet. Peak < 0.01 (-40dB)")

    critical_issues = [issue for issue in issues if issue.startswith("CRITICAL")]
    return len(critical_issues) == 0, issues


def estimate_thd(audio: np.ndarray) -> float:
    """执行 `estimate_thd` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        audio (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if len(audio) < 44100:
        audio = np.pad(audio, (0, 44100 - len(audio)), mode="constant")
    else:
        audio = audio[:44100]

    fft = np.fft.fft(audio)
    magnitude = np.abs(fft[: len(fft) // 2])

    if len(magnitude) < 2:
        return 0.0

    fundamental_bin = np.argmax(magnitude[1:]) + 1
    fundamental_energy = magnitude[fundamental_bin]

    if fundamental_energy < 1e-10:
        return 0.0

    harmonic_energy = 0.0
    for harmonic in range(2, 8):
        harmonic_bin = fundamental_bin * harmonic
        if harmonic_bin < len(magnitude):
            harmonic_energy += float(magnitude[harmonic_bin])

    thd = harmonic_energy / float(fundamental_energy)
    return min(thd, 1.0)


def build_validation_result(
    audio_output: np.ndarray,
    critical_issues: list[str],
    warnings: list[str],
    latency_ms: float,
    thd: float,
) -> dict[str, Any]:
    """构建validation result。自动生成注释，请校验并补充。
    
    Args:
        audio_output (Any): 参数说明。
        critical_issues (Any): 参数说明。
        warnings (Any): 参数说明。
        latency_ms (Any): 参数说明。
        thd (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    max_amplitude = np.abs(audio_output).max()
    output_peak_db = 20 * np.log10(max_amplitude + 1e-8)
    rms_level = 20 * np.log10(np.sqrt(np.mean(audio_output**2)) + 1e-8)

    return {
        "passed": len(critical_issues) == 0,
        "critical_issues": critical_issues,
        "warnings": warnings,
        "metrics": {
            "output_peak_db": output_peak_db,
            "thd": thd,
            "latency_ms": latency_ms,
            "rms_level": rms_level,
        },
    }


__all__ = [
    "check_output_safety",
    "estimate_thd",
    "build_validation_result",
]
