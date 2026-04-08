# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/__init__.py
"""audio_agent.analysis 对外统一导出入口。

这个文件的职责很简单：
1) 把 analysis 子模块中常用函数集中导出，降低调用方 import 复杂度；
2) 通过 `__all__` 明确公开 API，避免内部实现细节被误用；
3) 维持稳定的导入路径（便于后续重构内部文件结构而不影响外部代码）。

使用示例：
    from audio_agent.analysis import extract_features, snr_db, estimate_delay
"""

# 约束与 DSP 子包
from . import constraints
from . import dsp

# 环境感知子包
from . import environment

# 检索增强子包：Audio-RAG / 风格记忆
from . import features
from . import retrieval

# 频域基础工具：计算单边频谱
from .fft import compute_spectrum

# 时域电平与动态工具
from .dynamics import rms_db, peak_db, dynamic_range_db

# 延迟估计工具（基于互相关）
from .latency import estimate_delay

# 指标与特征提取核心函数
from .features import (
    snr_db,
    thd_percent,
    band_levels_db,
    estimate_noise_rms,
    frequency_response_deviation_db,
    stereo_consistency,
    hum_components_db,
    noise_floor_dbfs,
    clipping_events,
    zero_crossing_rate,
    spectral_shape_features,
    spectral_flux,
    harmonic_ratio,
    autocorr_pitch_confidence,
    clipping_ratio,
    dc_offset,
    envelope_attack_release,
    dynamic_range_percentile_db,
    spectral_contrast,
    crest_factor_db,
    short_time_energy_stats,
    silence_ratio,
    rms_fluctuation_db,
    extract_features,
    yin_f0,
    f0_stats,
    voice_activity_ratio,
    wpm_from_transcript,
    wpm_estimate,
    pitch_change_rate,
)

# 对外公开 API 清单：
# - 调用方使用 `from audio_agent.analysis import *` 时只会导入这里列出的名称；
# - 也作为“文档化接口”，告诉开发者哪些是稳定能力。
__all__ = [
    # 子包
    "constraints",
    "dsp",
    "environment",
    "features",
    "retrieval",
    # 基础
    "compute_spectrum",
    "rms_db",
    "peak_db",
    "dynamic_range_db",
    "estimate_delay",
    # 经典质量指标
    "snr_db",
    "thd_percent",
    "band_levels_db",
    "estimate_noise_rms",
    # 声卡调校增强
    "frequency_response_deviation_db",
    "stereo_consistency",
    "hum_components_db",
    "noise_floor_dbfs",
    "clipping_events",
    # 时频统计
    "zero_crossing_rate",
    "spectral_shape_features",
    "spectral_flux",
    "harmonic_ratio",
    "autocorr_pitch_confidence",
    "clipping_ratio",
    "dc_offset",
    "envelope_attack_release",
    "dynamic_range_percentile_db",
    "spectral_contrast",
    "crest_factor_db",
    "short_time_energy_stats",
    "silence_ratio",
    "rms_fluctuation_db",
    # 聚合入口
    "extract_features",
    # 语音相关
    "yin_f0",
    "f0_stats",
    "voice_activity_ratio",
    "wpm_from_transcript",
    "wpm_estimate",
    "pitch_change_rate",
]
