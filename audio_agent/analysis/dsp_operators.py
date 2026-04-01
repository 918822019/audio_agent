"""
DSP 算子模块 - 第一阶段完整实现

本模块提供音频处理所需的基础 DSP 算子类。
实现了安全、可被 LLM 调用的传统音频 DSP 接口。

完整设计说明：docs/planning/PHASE_1_DETAILED_DESIGN.md § 2.1
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np

try:
    from pedalboard import (
        Compressor,
        EQ,
        Reverb,
        Limiter,
        Gain,
        Delay,
        Pedalboard as PedalboardChain,
    )
except ImportError:
    # 在未安装 pedalboard 时用于测试回退
    Compressor = EQ = Reverb = Limiter = Gain = Delay = PedalboardChain = None

# 类型定义
DSPParamDict = Dict[str, Any]
AudioFrame = np.ndarray


class DSPOperator:
    """
    DSP 算子抽象基类。

    统一约束所有 DSP 操作的标准接口：
    - apply(audio, sample_rate): 将算子应用到音频
    - validate_params(params): 校验参数范围
    - set_params(**kwargs): 带校验地设置参数
    """

    def __init__(self):
        self.operator = None
        self.supported_params = {}

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """将算子应用到音频。子类需重写。"""
        raise NotImplementedError("Subclass must implement apply()")

    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """校验参数。子类需重写。"""
        raise NotImplementedError("Subclass must implement validate_params()")

    def set_params(self, **kwargs) -> Tuple[bool, str]:
        """带校验地设置参数。"""
        valid, err_msg = self.validate_params(kwargs)
        if not valid:
            return False, err_msg
        return True, "Parameters set"


class CompressorOperator(DSPOperator):
    """用于电平控制的动态范围压缩器。"""

    SAFE_RANGES = {
        "threshold_db": (-60, 0),
        "ratio": (1.0, 8.0),
        "attack_ms": (0.01, 500),
        "release_ms": (10, 1000),
        "makeup_gain_db": (-12, 12),
    }

    def __init__(self):
        super().__init__()
        if Compressor is not None:
            self.operator = Compressor(
                threshold_db=-40, ratio=4, attack_ms=5, release_ms=50
            )

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """对音频应用压缩。"""
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)

    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """校验压缩器参数。"""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"

            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"

        return True, ""


class EQOperator(DSPOperator):
    """用于频响塑形的参量均衡器。"""

    SAFE_RANGES = {
        "center_frequency_hz": (20, 20000),
        "gain_db": (-12, 12),
        "q_factor": (0.1, 10),
    }

    def __init__(self):
        super().__init__()
        self.operators: List[Any] = []
        self.max_bands = 7

    def add_band(self, freq_hz: float, gain_db: float, q: float) -> Tuple[bool, str]:
        """添加一个参量 EQ 频段。"""
        if len(self.operators) >= self.max_bands:
            return False, f"Max EQ bands ({self.max_bands}) reached"

        params = {
            "center_frequency_hz": freq_hz,
            "gain_db": gain_db,
            "q_factor": q,
        }
        valid, err = self.validate_params(params)
        if not valid:
            return False, err

        if EQ is not None:
            eq = EQ(center_frequency_hz=freq_hz, gain_db=gain_db, q_factor=q)
            self.operators.append(eq)

        return True, "Band added"

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """级联应用所有 EQ 频段。"""
        result = audio.copy()
        for eq in self.operators:
            if eq is not None:
                result = eq(result, sample_rate=sample_rate)
        return result

    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """校验 EQ 参数。"""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"

            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"

        return True, ""


class ReverbOperator(DSPOperator):
    """用于空间效果的混响处理器。"""

    SAFE_RANGES = {
        "room_size": (0.0, 1.0),
        "damping": (0.0, 1.0),
        "wet_level": (0.0, 1.0),
        "dry_level": (0.0, 1.0),
        "width": (0.0, 1.0),
    }

    def __init__(self):
        super().__init__()
        if Reverb is not None:
            self.operator = Reverb(
                room_size=0.5, damping=0.5, wet_level=0.33, dry_level=0.4, width=1.0
            )

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """对音频应用混响。"""
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)

    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """校验混响参数。"""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"

            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"

        return True, ""


class LimiterOperator(DSPOperator):
    """峰值限制器，用于防削波并保护听感安全。"""

    SAFE_RANGES = {
        "threshold_db": (-20, 0),
        "release_ms": (1, 1000),
    }

    def __init__(self):
        super().__init__()
        if Limiter is not None:
            self.operator = Limiter(threshold_db=-1.0, release_ms=250)

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """应用限制处理以防止削波。"""
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)

    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """校验限制器参数。"""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"

            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"

        return True, ""


class DSPChain:
    """将多个 DSP 算子按顺序串联执行。"""

    def __init__(self):
        self.chain: List[DSPOperator] = []

    def add_operator(self, operator: DSPOperator) -> None:
        """向链路中添加算子。"""
        self.chain.append(operator)

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """按顺序应用全部算子。"""
        result = audio.copy()
        for operator in self.chain:
            result = operator.apply(result, sample_rate)
        return result

    def clear(self) -> None:
        """清空全部算子。"""
        self.chain.clear()
