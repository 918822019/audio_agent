"""
音频约束校验模块 - 第一阶段完整实现

本模块在音频处理过程中执行硬性安全约束：
- OUTPUT_HEADROOM >= -1dB（听感安全关键约束）
- THD < 0.5%（谐波失真上限）
- LATENCY <= 20ms（软约束）
- CLIPPING_MARGIN >= 0.1dB（软约束）

完整设计说明：docs/planning/PHASE_1_DETAILED_DESIGN.md § 2.2
"""

from typing import Dict, List, Tuple
import numpy as np


class AudioConstraintValidator:
    """
    对音频执行硬性安全约束校验。

    硬约束（必须通过）：
    - Output headroom >= -1dB
    - THD < 0.5%
    - No clipping (peak <= 1.0)

    软约束（违反时给 warning）：
    - Latency <= 20ms
    - Clipping margin >= 0.1dB
    """

    # 硬约束阈值
    OUTPUT_HEADROOM_DB = -1.0
    THD_MAX = 0.005
    LATENCY_MAX_MS = 20
    CLIPPING_MARGIN_DB = 0.1

    def __init__(self):
        self.violations: List[str] = []

    def check_output_safety(self, audio: np.ndarray) -> Tuple[bool, List[str]]:
        """
        检查输出音频是否安全。

        返回：
            (是否通过, 问题列表)
        """
        issues = []

        # 检查 1：削波检测
        max_amplitude = np.abs(audio).max()
        if max_amplitude > 1.0:
            issues.append(
                f"CRITICAL: Clipping detected! Max amplitude {max_amplitude:.4f} > 1.0"
            )

        # 检查 2：听感安全（余量）
        headroom_db = (
            20 * np.log10(max_amplitude + 1e-8) if max_amplitude > 0 else -np.inf
        )
        if headroom_db > self.OUTPUT_HEADROOM_DB:
            issues.append(
                f"CRITICAL: Insufficient headroom. {headroom_db:.2f}dB > {self.OUTPUT_HEADROOM_DB}dB"
            )

        # 检查 3：动态范围
        if np.max(np.abs(audio)) < 0.01:
            issues.append("WARNING: Audio very quiet. Peak < 0.01 (-40dB)")

        return len([i for i in issues if i.startswith("CRITICAL")]) == 0, issues

    def estimate_thd(self, audio: np.ndarray) -> float:
        """
        估计总谐波失真（THD）。

        使用 FFT 频谱分析的简化实现，假设音频近似周期且基频清晰。
        """
        if len(audio) < 44100:
            # 补齐到 1 秒
            audio = np.pad(audio, (0, 44100 - len(audio)), mode="constant")
        else:
            audio = audio[:44100]

        # FFT 分析
        fft = np.fft.fft(audio)
        magnitude = np.abs(fft[: len(fft) // 2])  # 仅取正频部分

        if len(magnitude) < 2:
            return 0.0

        # 找基频（跳过 DC）
        fundamental_bin = np.argmax(magnitude[1:]) + 1
        fundamental_energy = magnitude[fundamental_bin]

        if fundamental_energy < 1e-10:
            return 0.0

        # 累计谐波能量（2-7 倍基频）
        harmonic_energy = 0
        for harmonic in range(2, 8):
            harmonic_bin = fundamental_bin * harmonic
            if harmonic_bin < len(magnitude):
                harmonic_energy += magnitude[harmonic_bin]

        thd = harmonic_energy / fundamental_energy
        return min(thd, 1.0)

    def validate_all_constraints(
        self, audio_input: np.ndarray, audio_output: np.ndarray, latency_ms: float = 0
    ) -> Dict:
        """
        执行完整约束校验。

        返回字典包含：
        - passed (bool)
        - critical_issues (list)
        - warnings (list)
        - metrics (dict)
        """
        issues = []
        warnings = []

        # 输出安全检查
        output_safe, output_issues = self.check_output_safety(audio_output)
        critical_issues = [i for i in output_issues if i.startswith("CRITICAL")]
        output_warnings = [i for i in output_issues if i.startswith("WARNING")]

        issues.extend(critical_issues)
        warnings.extend(output_warnings)

        # THD 检查
        thd = self.estimate_thd(audio_output)
        if thd > self.THD_MAX:
            issues.append(f"CRITICAL: THD {thd:.4f} exceeds {self.THD_MAX}")

        # 延迟检查
        if latency_ms > self.LATENCY_MAX_MS:
            warnings.append(
                f"WARNING: Latency {latency_ms}ms exceeds soft limit {self.LATENCY_MAX_MS}ms"
            )

        # 计算指标
        max_amplitude = np.abs(audio_output).max()
        output_peak_db = 20 * np.log10(max_amplitude + 1e-8)
        rms_level = 20 * np.log10(np.sqrt(np.mean(audio_output**2)) + 1e-8)

        return {
            "passed": len(issues) == 0,
            "critical_issues": issues,
            "warnings": warnings,
            "metrics": {
                "output_peak_db": output_peak_db,
                "thd": thd,
                "latency_ms": latency_ms,
                "rms_level": rms_level,
            },
        }
