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
