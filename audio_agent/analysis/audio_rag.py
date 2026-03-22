"""
Audio-RAG Memory System - Phase 2 Implementation

This module implements style memory and retrieval using CLAP embeddings.
Enables LLM to learn from professional reference tracks and apply similar
styles to user audio.

Full design specification: docs/planning/PHASE_1_DETAILED_DESIGN.md (extends to Phase 2)
"""

from typing import Dict, List, Tuple, Any, Optional
import numpy as np
from dataclasses import dataclass


@dataclass
class StyleReference:
    """A reference audio track with extracted style characteristics."""

    track_id: str
    title: str
    style_tags: List[str]  # e.g., ["warm", "bright", "punchy"]
    clap_embedding: Optional[np.ndarray] = None  # CLAP model embedding
    dsp_params: Optional[Dict[str, Any]] = None  # Applied DSP parameters


class AudioRAGSystem:
    """
    Audio Retrieval-Augmented Generation system using CLAP embeddings.

    Allows the agent to:
    1. Build a knowledge base of professional reference tracks
    2. Extract CLAP embeddings from user audio
    3. Retrieve similar professional presets
    4. Apply learned parameters to user audio
    """

    def __init__(self, embedding_dim: int = 512):
        """
        Initialize Audio-RAG system.

        Args:
            embedding_dim: Dimension of CLAP embeddings (default 512 for CLAP-LAION)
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
        Add a professional reference track to the knowledge base.

        Args:
            track_id: Unique identifier for the track
            title: Track name/description
            style_tags: Human-readable style descriptors
            clap_embedding: CLAP model embedding vector
            dsp_params: DSP parameters that achieve this style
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
        Retrieve most similar professional styles for user audio.

        Uses cosine similarity on CLAP embeddings.

        Args:
            user_embedding: CLAP embedding of user audio
            top_k: Number of results to return

        Returns:
            List of (StyleReference, similarity_score) tuples, ranked by similarity
        """
        if len(self.embeddings_index) == 0:
            return []

        # Normalize embeddings for cosine similarity
        user_norm = user_embedding / (np.linalg.norm(user_embedding) + 1e-8)

        similarities = []
        for track_id, ref_embedding in self.embeddings_index:
            ref_norm = ref_embedding / (np.linalg.norm(ref_embedding) + 1e-8)
            similarity = np.dot(user_norm, ref_norm)
            similarities.append((track_id, similarity))

        # Sort by similarity (descending) and return top_k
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
        Get style recommendations and suggested DSP parameters.

        Args:
            user_embedding: CLAP embedding of user audio
            user_prompt: User's style description (e.g., "warmer, more punchy")

        Returns:
            Dict with recommendations, tags, and suggested parameters
        """
        # Retrieve similar styles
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

            # Average DSP parameters (weighted by similarity)
            if reference.dsp_params:
                for param_name, param_value in reference.dsp_params.items():
                    if param_name not in aggregated_params:
                        aggregated_params[param_name] = []
                    aggregated_params[param_name].append((param_value, similarity))

        # Calculate weighted average for parameters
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
        """Get statistics about the reference knowledge base."""
        return {
            "num_references": len(self.references),
            "embedding_dim": self.embedding_dim,
            "unique_styles": len(
                set(tag for ref in self.references.values() for tag in ref.style_tags)
            ),
        }


class CLAPEmbeddingSimulator:
    """
    Simulator for CLAP embeddings (for testing without the actual model).

    In production, use the actual CLAP model from:
    https://github.com/openai/CLAP
    """

    @staticmethod
    def generate_test_embedding(
        dimension: int = 512,
        seed: Optional[int] = None,
    ) -> np.ndarray:
        """Generate a synthetic CLAP embedding for testing."""
        if seed is not None:
            np.random.seed(seed)
        embedding = np.random.randn(dimension).astype(np.float32)
        return embedding / np.linalg.norm(embedding)  # Normalize
