from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class EnvironmentType(Enum):
    """音频录制所处物理环境类型。"""

    UNTREATED_ROOM = "untreated"
    TREATED_STUDIO = "studio"
    OUTDOOR = "outdoor"
    CONFINED_SPACE = "confined"
    LIVE_VENUE = "live"


@dataclass
class EnvironmentAnalysis:
    """基于视觉上下文的录制环境分析结果。"""

    environment_type: EnvironmentType
    room_size_m2: float
    reflection_coeff: float
    dominant_frequencies: list[float]
    estimated_rt60: float


__all__ = ["EnvironmentType", "EnvironmentAnalysis"]
