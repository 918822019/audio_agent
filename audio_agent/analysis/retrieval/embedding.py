from __future__ import annotations

from typing import Optional

import numpy as np


class CLAPEmbeddingSimulator:
    """CLAP 向量模拟器（用于无真实模型时的测试）。"""

    @staticmethod
    def generate_test_embedding(
        dimension: int = 512,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """生成用于测试的模拟 CLAP 向量。"""
        rng = np.random.default_rng(seed)
        embedding = rng.standard_normal(dimension).astype(np.float32)
        return embedding / np.linalg.norm(embedding)


__all__ = ["CLAPEmbeddingSimulator"]
