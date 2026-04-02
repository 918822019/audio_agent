from __future__ import annotations

from typing import Any

from .backend import EQ
from .base import DSPOperator
from .base import validate_param_ranges
from .types import AudioFrame
from .types import DSPParamDict


class EQOperator(DSPOperator):
    """用于频响塑形的参量均衡器。"""

    SAFE_RANGES = {
        "center_frequency_hz": (20, 20000),
        "gain_db": (-12, 12),
        "q_factor": (0.1, 10),
    }

    def __init__(self):
        super().__init__()
        self.supported_params = dict(self.SAFE_RANGES)
        self.operators: list[Any] = []
        self.max_bands = 7

    def add_band(
        self,
        freq_hz: float,
        gain_db: float,
        q: float,
    ) -> tuple[bool, str]:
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
            eq = EQ(
                center_frequency_hz=freq_hz,
                gain_db=gain_db,
                q_factor=q,
            )
            self.operators.append(eq)

        return True, "Band added"

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        result = audio.copy()
        for eq in self.operators:
            if eq is not None:
                result = eq(result, sample_rate=sample_rate)
        return result

    def validate_params(self, params: DSPParamDict) -> tuple[bool, str]:
        return validate_param_ranges(params, self.SAFE_RANGES)


__all__ = ["EQOperator"]
