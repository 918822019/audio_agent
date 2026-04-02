from __future__ import annotations

from .backend import Limiter
from .base import DSPOperator
from .base import validate_param_ranges
from .types import AudioFrame
from .types import DSPParamDict


class LimiterOperator(DSPOperator):
    """峰值限制器，用于防削波并保护听感安全。"""

    SAFE_RANGES = {
        "threshold_db": (-20, 0),
        "release_ms": (1, 1000),
    }

    def __init__(self):
        super().__init__()
        self.supported_params = dict(self.SAFE_RANGES)
        if Limiter is not None:
            self.operator = Limiter(threshold_db=-1.0, release_ms=250)

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)

    def validate_params(self, params: DSPParamDict) -> tuple[bool, str]:
        return validate_param_ranges(params, self.SAFE_RANGES)


__all__ = ["LimiterOperator"]
