# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_analysis_dsp_structure.py
import importlib

import numpy as np

from audio_agent.analysis.dsp import CompressorOperator
from audio_agent.analysis.dsp import DSPChain
from audio_agent.analysis.dsp import EQOperator


# 函数 `test_dsp_compat_module_reexports_dsp_symbols`：自动注释模板，需补充详细说明（Google 风格）。
def test_dsp_compat_module_reexports_dsp_symbols():
    compat_module = importlib.import_module("audio_agent.analysis.dsp_operators")
    dsp_module = importlib.import_module("audio_agent.analysis.dsp")

    assert compat_module.DSPChain is dsp_module.DSPChain
    assert compat_module.CompressorOperator is dsp_module.CompressorOperator
    assert compat_module.EQOperator is dsp_module.EQOperator


# 函数 `test_analysis_package_exposes_dsp_subpackage`：自动注释模板，需补充详细说明（Google 风格）。
def test_analysis_package_exposes_dsp_subpackage():
    import audio_agent.analysis as analysis

    assert analysis.dsp.DSPChain is DSPChain
    assert analysis.dsp.CompressorOperator is CompressorOperator
    assert analysis.dsp.EQOperator is EQOperator


# 函数 `test_dsp_chain_and_eq_operator_basic_flow`：自动注释模板，需补充详细说明（Google 风格）。
def test_dsp_chain_and_eq_operator_basic_flow():
    audio = np.linspace(-0.5, 0.5, 32, dtype=np.float32)
    chain = DSPChain()
    chain.add_operator(CompressorOperator())

    result = chain.apply(audio, sample_rate=48000)
    assert result.shape == audio.shape

    eq = EQOperator()
    success, message = eq.add_band(1000.0, 3.0, 1.0)
    assert success
    assert message == "Band added"
