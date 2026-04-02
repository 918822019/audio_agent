from __future__ import annotations

from typing import Any

import numpy as np

from .processing import EnvironmentAwareProcessor


class RealTimeAudioStream:
    """支持实时流式处理中的在线环境自适应。"""

    def __init__(self, processor: EnvironmentAwareProcessor):
        self.processor = processor
        self.buffer_frames: list[np.ndarray] = []
        self.frame_size = 2048

    def add_audio_frame(self, frame: np.ndarray) -> np.ndarray | None:
        self.buffer_frames.append(frame)

        if len(self.buffer_frames) >= 4:
            buffered_audio = np.concatenate(self.buffer_frames)
            self.buffer_frames = []
            return buffered_audio

        return None

    def get_stats(self) -> dict[str, Any]:
        return {
            "buffered_frames": len(self.buffer_frames),
            "latency_ms": (
                len(self.buffer_frames) * self.frame_size / 44100 * 1000
            ),
        }


__all__ = ["RealTimeAudioStream"]
