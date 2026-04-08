# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dsp/compressor.py
from __future__ import annotations

from .backend import Compressor
from .base import DSPOperator
from .base import validate_param_ranges
from .types import AudioFrame
from .types import DSPParamDict


# 类 `CompressorOperator`：自动注释模板，需补充详细说明（Google 风格）。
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
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        super().__init__()
        self.supported_params = dict(self.SAFE_RANGES)
        if Compressor is not None:
            self.operator = Compressor(
                threshold_db=-40,
                ratio=4,
                attack_ms=5,
                release_ms=50,
            )

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """应用。自动生成注释，请校验并补充。
        
        Args:
            audio (Any): 参数说明。
            sample_rate (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)

    def validate_params(self, params: DSPParamDict) -> tuple[bool, str]:
        """执行 `validate_params` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            params (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return validate_param_ranges(params, self.SAFE_RANGES)


__all__ = ["CompressorOperator"]
