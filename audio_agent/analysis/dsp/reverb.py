from __future__ import annotations

from .backend import Reverb
from .base import DSPOperator
from .base import validate_param_ranges
from .types import AudioFrame
from .types import DSPParamDict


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
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)

    def validate_params(self, params: DSPParamDict) -> tuple[bool, str]:
        return validate_param_ranges(params, self.SAFE_RANGES)


__all__ = ["ReverbOperator"]
