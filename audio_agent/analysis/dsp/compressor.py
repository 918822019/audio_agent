from __future__ import annotations

from .backend import Compressor
from .base import DSPOperator
from .base import validate_param_ranges
from .types import AudioFrame
from .types import DSPParamDict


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
        self.supported_params = dict(self.SAFE_RANGES)
        if Compressor is not None:
            self.operator = Compressor(
                threshold_db=-40,
                ratio=4,
                attack_ms=5,
                release_ms=50,
            )

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)

    def validate_params(self, params: DSPParamDict) -> tuple[bool, str]:
        return validate_param_ranges(params, self.SAFE_RANGES)


__all__ = ["CompressorOperator"]
