# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dsp_operators.py
"""兼容导出：DSP 真实实现已迁到 `analysis.dsp/`。"""

from audio_agent.analysis.dsp import AudioFrame
from audio_agent.analysis.dsp import CompressorOperator
from audio_agent.analysis.dsp import DSPChain
from audio_agent.analysis.dsp import DSPOperator
from audio_agent.analysis.dsp import DSPParamDict
from audio_agent.analysis.dsp import EQOperator
from audio_agent.analysis.dsp import LimiterOperator
from audio_agent.analysis.dsp import ReverbOperator

__all__ = [
    "DSPParamDict",
    "AudioFrame",
    "DSPOperator",
    "CompressorOperator",
    "EQOperator",
    "ReverbOperator",
    "LimiterOperator",
    "DSPChain",
]
