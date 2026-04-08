# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_analysis_metrics_structure.py
import importlib

import numpy as np

from audio_agent.analysis.features import extract_features
from audio_agent.analysis.features import snr_db


# 函数 `test_metrics_compat_module_reexports_feature_symbols`：自动注释模板，需补充详细说明（Google 风格）。
def test_metrics_compat_module_reexports_feature_symbols():
    compat_module = importlib.import_module("audio_agent.analysis.metrics")
    features_module = importlib.import_module("audio_agent.analysis.features")

    assert compat_module.extract_features is features_module.extract_features
    assert compat_module.snr_db is features_module.snr_db


# 函数 `test_analysis_package_exposes_features_subpackage`：自动注释模板，需补充详细说明（Google 风格）。
def test_analysis_package_exposes_features_subpackage():
    import audio_agent.analysis as analysis

    assert analysis.features.extract_features is extract_features
    assert analysis.features.snr_db is snr_db


# 函数 `test_features_extract_features_basic_flow`：自动注释模板，需补充详细说明（Google 风格）。
def test_features_extract_features_basic_flow():
    samplerate = 16000
    t = np.arange(0, 0.5, 1.0 / samplerate)
    signal = 0.3 * np.sin(2 * np.pi * 220.0 * t)

    feats = extract_features(signal, samplerate)

    assert "rms_db" in feats
    assert "snr_db_est" in feats
    assert "spectral_centroid_hz" in feats
