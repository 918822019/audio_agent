# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/retrieval/models.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


# 类 `StyleReference`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class StyleReference:
    """带有已提取风格特征的参考音轨。"""

    track_id: str
    title: str
    style_tags: list[str]
    clap_embedding: np.ndarray | None = None
    dsp_params: dict[str, Any] | None = None


__all__ = ["StyleReference"]
