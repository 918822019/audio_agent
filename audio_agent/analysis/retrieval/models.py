from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np


@dataclass
class StyleReference:
    """带有已提取风格特征的参考音轨。"""

    track_id: str
    title: str
    style_tags: list[str]
    clap_embedding: np.ndarray | None = None
    dsp_params: dict[str, Any] | None = None


__all__ = ["StyleReference"]
