# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dsp/types.py
from __future__ import annotations

from typing import Any

import numpy as np


DSPParamDict = dict[str, Any]
AudioFrame = np.ndarray


__all__ = ["DSPParamDict", "AudioFrame"]
