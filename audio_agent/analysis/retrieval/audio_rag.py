# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/retrieval/audio_rag.py
from __future__ import annotations

from typing import Any

import numpy as np

from .models import StyleReference


def _cosine_similarity(left: np.ndarray, right: np.ndarray) -> float:
    """执行 `_cosine_similarity` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        left (Any): 参数说明。
        right (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    left_norm = left / (np.linalg.norm(left) + 1e-8)
    right_norm = right / (np.linalg.norm(right) + 1e-8)
    return float(np.dot(left_norm, right_norm))


def _weighted_average(values_with_weights: list[tuple[float, float]]) -> float:
    """执行 `_weighted_average` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        values_with_weights (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    total_weight = sum(weight for _, weight in values_with_weights)
    weighted_sum = sum(value * weight for value, weight in values_with_weights)
    return float(weighted_sum / total_weight)


class AudioRAGSystem:
    """使用 CLAP 向量的音频检索增强生成系统。"""

    def __init__(self, embedding_dim: int = 512):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            embedding_dim (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.embedding_dim = embedding_dim
        self.references: dict[str, StyleReference] = {}
        self.embeddings_index: list[tuple[str, np.ndarray]] = []

    def add_reference_track(
        self,
        track_id: str,
        title: str,
        style_tags: list[str],
        clap_embedding: np.ndarray,
        dsp_params: dict[str, Any],
    ) -> None:
        """将一条专业参考音轨加入知识库。"""
        if clap_embedding.shape[0] != self.embedding_dim:
            raise ValueError(
                f"Embedding dimension {clap_embedding.shape[0]} "
                f"does not match expected {self.embedding_dim}"
            )

        reference = StyleReference(
            track_id=track_id,
            title=title,
            style_tags=style_tags,
            clap_embedding=clap_embedding,
            dsp_params=dsp_params,
        )

        self.references[track_id] = reference
        self.embeddings_index.append((track_id, clap_embedding))

    def retrieve_similar_styles(
        self,
        user_embedding: np.ndarray,
        top_k: int = 5,
    ) -> list[tuple[StyleReference, float]]:
        """为用户音频检索最相似的专业风格。"""
        if len(self.embeddings_index) == 0:
            return []

        similarities: list[tuple[str, float]] = []
        for track_id, ref_embedding in self.embeddings_index:
            similarity = _cosine_similarity(user_embedding, ref_embedding)
            similarities.append((track_id, similarity))

        similarities.sort(key=lambda item: item[1], reverse=True)

        results: list[tuple[StyleReference, float]] = []
        for track_id, score in similarities[:top_k]:
            results.append((self.references[track_id], float(score)))
        return results

    def get_style_recommendations(
        self,
        user_embedding: np.ndarray,
        user_prompt: str,
    ) -> dict[str, Any]:
        """获取风格推荐与建议的 DSP 参数。"""
        similar_styles = self.retrieve_similar_styles(user_embedding, top_k=3)

        if not similar_styles:
            return {
                "status": "no_references_available",
                "recommendations": [],
            }

        recommendations: list[dict[str, Any]] = []
        aggregated_params: dict[str, list[tuple[float, float]]] = {}

        for reference, similarity in similar_styles:
            recommendations.append(
                {
                    "title": reference.title,
                    "style_tags": reference.style_tags,
                    "similarity": similarity,
                    "dsp_params": reference.dsp_params,
                }
            )

            if reference.dsp_params:
                for param_name, param_value in reference.dsp_params.items():
                    aggregated_params.setdefault(param_name, [])
                    aggregated_params[param_name].append(
                        (float(param_value), similarity)
                    )

        suggested_params = {
            param_name: _weighted_average(values_with_weights)
            for param_name, values_with_weights in aggregated_params.items()
            if values_with_weights
        }

        return {
            "status": "success",
            "recommendations": recommendations,
            "suggested_dsp_params": suggested_params,
            "user_prompt": user_prompt,
        }

    def get_knowledge_base_stats(self) -> dict[str, Any]:
        """获取参考知识库的统计信息。"""
        return {
            "num_references": len(self.references),
            "embedding_dim": self.embedding_dim,
            "unique_styles": len(
                {
                    tag
                    for reference in self.references.values()
                    for tag in reference.style_tags
                }
            ),
        }


__all__ = ["AudioRAGSystem"]
