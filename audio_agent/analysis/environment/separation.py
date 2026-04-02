from __future__ import annotations

import numpy as np


class SourceSeparationModel:
    """模拟 Demucs 的源分离能力。"""

    def __init__(self):
        self.sources = ["vocals", "drums", "bass", "other"]

    def separate(
        self,
        audio: np.ndarray,
        sr: int = 44100,
    ) -> dict[str, np.ndarray]:
        _ = sr
        separated: dict[str, np.ndarray] = {}
        num_sources = len(self.sources)

        for index, source in enumerate(self.sources):
            start_band = index * len(audio) // num_sources
            end_band = (index + 1) * len(audio) // num_sources
            separated[source] = audio[start_band:end_band]

        return separated


__all__ = ["SourceSeparationModel"]
