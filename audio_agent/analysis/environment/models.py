# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/environment/models.py
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


# 类 `EnvironmentType`：自动注释模板，需补充详细说明（Google 风格）。
class EnvironmentType(Enum):
    """音频录制所处物理环境类型。"""

    UNTREATED_ROOM = "untreated"
    TREATED_STUDIO = "studio"
    OUTDOOR = "outdoor"
    CONFINED_SPACE = "confined"
    LIVE_VENUE = "live"


# 类 `EnvironmentAnalysis`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class EnvironmentAnalysis:
    """基于视觉上下文的录制环境分析结果。"""

    environment_type: EnvironmentType
    room_size_m2: float
    reflection_coeff: float
    dominant_frequencies: list[float]
    estimated_rt60: float


__all__ = ["EnvironmentType", "EnvironmentAnalysis"]
