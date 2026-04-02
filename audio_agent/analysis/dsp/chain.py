from __future__ import annotations

from .base import DSPOperator
from .types import AudioFrame


class DSPChain:
    """将多个 DSP 算子按顺序串联执行。"""

    def __init__(self):
        self.chain: list[DSPOperator] = []

    def add_operator(self, operator: DSPOperator) -> None:
        self.chain.append(operator)

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        result = audio.copy()
        for operator in self.chain:
            result = operator.apply(result, sample_rate)
        return result

    def clear(self) -> None:
        self.chain.clear()


__all__ = ["DSPChain"]
