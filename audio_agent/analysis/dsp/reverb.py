# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dsp/reverb.py
from __future__ import annotations

from .backend import Reverb
from .base import DSPOperator
from .base import validate_param_ranges
from .types import AudioFrame
from .types import DSPParamDict


# 类 `ReverbOperator`：自动注释模板，需补充详细说明（Google 风格）。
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
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        super().__init__()
        self.supported_params = dict(self.SAFE_RANGES)
        if Reverb is not None:
            self.operator = Reverb(
                room_size=0.5,
                damping=0.5,
                wet_level=0.33,
                dry_level=0.4,
                width=1.0,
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


__all__ = ["ReverbOperator"]
