from __future__ import annotations

from typing import Any
from typing import Mapping

from .types import AudioFrame
from .types import DSPParamDict


def validate_param_ranges(
    params: DSPParamDict,
    safe_ranges: Mapping[str, tuple[float | int, float | int]],
) -> tuple[bool, str]:
    for param, value in params.items():
        if param not in safe_ranges:
            return False, f"Unknown parameter: {param}"

        min_val, max_val = safe_ranges[param]
        if not (min_val <= value <= max_val):
            return (
                False,
                f"{param}={value} out of range [{min_val}, {max_val}]",
            )

    return True, ""


class DSPOperator:
    """DSP 算子抽象基类。"""

    def __init__(self):
        self.operator: Any = None
        self.supported_params: dict[str, tuple[float, float]] = {}

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        raise NotImplementedError("Subclass must implement apply()")

    def validate_params(self, params: DSPParamDict) -> tuple[bool, str]:
        raise NotImplementedError("Subclass must implement validate_params()")

    def set_params(self, **kwargs: Any) -> tuple[bool, str]:
        valid, err_msg = self.validate_params(kwargs)
        if not valid:
            return False, err_msg
        return True, "Parameters set"


__all__ = ["DSPOperator", "validate_param_ranges"]
