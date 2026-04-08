# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/environment/streaming.py
from __future__ import annotations

from typing import Any

import numpy as np

from .processing import EnvironmentAwareProcessor


class RealTimeAudioStream:
    """支持实时流式处理中的在线环境自适应。"""

    def __init__(self, processor: EnvironmentAwareProcessor):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            processor (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.processor = processor
        self.buffer_frames: list[np.ndarray] = []
        self.frame_size = 2048

    def add_audio_frame(self, frame: np.ndarray) -> np.ndarray | None:
        """执行 `add_audio_frame` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            frame (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        self.buffer_frames.append(frame)

        if len(self.buffer_frames) >= 4:
            buffered_audio = np.concatenate(self.buffer_frames)
            self.buffer_frames = []
            return buffered_audio

        return None

    def get_stats(self) -> dict[str, Any]:
        """获取stats。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return {
            "buffered_frames": len(self.buffer_frames),
            "latency_ms": (
                len(self.buffer_frames) * self.frame_size / 44100 * 1000
            ),
        }


__all__ = ["RealTimeAudioStream"]
