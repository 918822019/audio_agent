# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dsp/limiter.py
from __future__ import annotations

from .backend import Limiter
from .base import DSPOperator
from .base import validate_param_ranges
from .types import AudioFrame
from .types import DSPParamDict


# 类 `LimiterOperator`：自动注释模板，需补充详细说明（Google 风格）。
class LimiterOperator(DSPOperator):
    """峰值限制器，用于防削波并保护听感安全。"""

    SAFE_RANGES = {
        "threshold_db": (-20, 0),
        "release_ms": (1, 1000),
    }

    def __init__(self):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        super().__init__()
        self.supported_params = dict(self.SAFE_RANGES)
        if Limiter is not None:
            self.operator = Limiter(threshold_db=-1.0, release_ms=250)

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


__all__ = ["LimiterOperator"]
