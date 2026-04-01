"""
Audio-RAG 记忆系统 - 第二阶段实现

本模块基于 CLAP 向量实现风格记忆与检索。
它使 LLM 能够从专业参考音轨中学习，并将相近风格应用到用户音频。

完整设计说明见：docs/planning/PHASE_1_DETAILED_DESIGN.md（扩展到第二阶段）
"""

from typing import Dict, List, Tuple, Any, Optional
import numpy as np
from dataclasses import dataclass


@dataclass
class StyleReference:
    """带有已提取风格特征的参考音轨。"""

    track_id: str
    title: str
    style_tags: List[str]  # 例如： ["warm", "bright", "punchy"]
    clap_embedding: Optional[np.ndarray] = None  # CLAP 模型向量
    dsp_params: Optional[Dict[str, Any]] = None  # 已应用的 DSP 参数


class AudioRAGSystem:
    """
    使用 CLAP 向量的音频检索增强生成系统。

    支持智能体执行：
    1. 构建专业参考音轨知识库
    2. 从用户音频提取 CLAP 向量
    3. 检索相似的专业预设
    4. 将学习到的参数应用到用户音频
    """

    def __init__(self, embedding_dim: int = 512):
        """
        初始化 Audio-RAG 系统。

        参数：
            embedding_dim: CLAP 向量维度（CLAP-LAION 默认 512）
        """
        self.embedding_dim = embedding_dim
        self.references: Dict[str, StyleReference] = {}
        self.embeddings_index: List[Tuple[str, np.ndarray]] = []

    def add_reference_track(
        self,
        track_id: str,
        title: str,
        style_tags: List[str],
        clap_embedding: np.ndarray,
        dsp_params: Dict[str, Any],
    ) -> None:
        """
        将一条专业参考音轨加入知识库。

        参数：
            track_id: 音轨唯一标识
            title: 音轨名称/描述
            style_tags: 可读的风格标签
            clap_embedding: CLAP 模型向量
            dsp_params: 实现该风格的 DSP 参数
        """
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
    ) -> List[Tuple[StyleReference, float]]:
        """
        为用户音频检索最相似的专业风格。

        基于 CLAP 向量使用余弦相似度。

        参数：
            user_embedding: 用户音频的 CLAP 向量
            top_k: 返回结果数量

        返回：
            按相似度排序的 (StyleReference, similarity_score) 列表
        """
        if len(self.embeddings_index) == 0:
            return []

        # 为余弦相似度计算做向量归一化
        user_norm = user_embedding / (np.linalg.norm(user_embedding) + 1e-8)

        similarities = []
        for track_id, ref_embedding in self.embeddings_index:
            ref_norm = ref_embedding / (np.linalg.norm(ref_embedding) + 1e-8)
            similarity = np.dot(user_norm, ref_norm)
            similarities.append((track_id, similarity))

        # 按相似度降序排序并返回 top_k
        similarities.sort(key=lambda x: x[1], reverse=True)

        results = []
        for track_id, score in similarities[:top_k]:
            reference = self.references[track_id]
            results.append((reference, float(score)))

        return results

    def get_style_recommendations(
        self,
        user_embedding: np.ndarray,
        user_prompt: str,
    ) -> Dict[str, Any]:
        """
        获取风格推荐与建议的 DSP 参数。

        参数：
            user_embedding: 用户音频的 CLAP 向量
            user_prompt: 用户风格描述（例如“更暖、更有冲击力”）

        返回：
            包含推荐结果、标签和建议参数的字典
        """
        # 检索相似风格
        similar_styles = self.retrieve_similar_styles(user_embedding, top_k=3)

        if not similar_styles:
            return {
                "status": "no_references_available",
                "recommendations": [],
            }

        recommendations = []
        aggregated_params = {}

        for reference, similarity in similar_styles:
            recommendations.append(
                {
                    "title": reference.title,
                    "style_tags": reference.style_tags,
                    "similarity": similarity,
                    "dsp_params": reference.dsp_params,
                }
            )

            # 对 DSP 参数按相似度加权求均值
            if reference.dsp_params:
                for param_name, param_value in reference.dsp_params.items():
                    if param_name not in aggregated_params:
                        aggregated_params[param_name] = []
                    aggregated_params[param_name].append((param_value, similarity))

        # 计算各参数的加权平均值
        suggested_params = {}
        for param_name, values_with_weights in aggregated_params.items():
            if values_with_weights:
                total_weight = sum(w for _, w in values_with_weights)
                weighted_sum = sum(v * w for v, w in values_with_weights)
                suggested_params[param_name] = weighted_sum / total_weight

        return {
            "status": "success",
            "recommendations": recommendations,
            "suggested_dsp_params": suggested_params,
            "user_prompt": user_prompt,
        }

    def get_knowledge_base_stats(self) -> Dict[str, Any]:
        """获取参考知识库的统计信息。"""
        return {
            "num_references": len(self.references),
            "embedding_dim": self.embedding_dim,
            "unique_styles": len(
                set(tag for ref in self.references.values() for tag in ref.style_tags)
            ),
        }


class CLAPEmbeddingSimulator:
    """
    CLAP 向量模拟器（用于无真实模型时的测试）。

    生产环境请使用真实 CLAP 模型：
    https://github.com/openai/CLAP
    """

    @staticmethod
    def generate_test_embedding(
        dimension: int = 512,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """生成用于测试的模拟 CLAP 向量。"""
        if seed is not None:
            np.random.seed(seed)
        embedding = np.random.randn(dimension).astype(np.float32)
        return embedding / np.linalg.norm(embedding)  # 归一化
