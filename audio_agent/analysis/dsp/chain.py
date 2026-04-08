# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dsp/chain.py
from __future__ import annotations

from .base import DSPOperator
from .types import AudioFrame


class DSPChain:
    """将多个 DSP 算子按顺序串联执行。"""

    def __init__(self):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self.chain: list[DSPOperator] = []

    def add_operator(self, operator: DSPOperator) -> None:
        """执行 `add_operator` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            operator (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.chain.append(operator)

    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """应用。自动生成注释，请校验并补充。
        
        Args:
            audio (Any): 参数说明。
            sample_rate (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        result = audio.copy()
        for operator in self.chain:
            result = operator.apply(result, sample_rate)
        return result

    def clear(self) -> None:
        """执行 `clear` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self.chain.clear()


__all__ = ["DSPChain"]
