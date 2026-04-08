# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_analysis_audio_rag_structure.py
import importlib

import numpy as np

from audio_agent.analysis.retrieval import AudioRAGSystem
from audio_agent.analysis.retrieval import CLAPEmbeddingSimulator
from audio_agent.analysis.retrieval import StyleReference


# 函数 `test_audio_rag_compat_module_reexports_retrieval_symbols`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_rag_compat_module_reexports_retrieval_symbols():
    compat_module = importlib.import_module("audio_agent.analysis.audio_rag")
    retrieval_module = importlib.import_module(
        "audio_agent.analysis.retrieval"
    )

    assert compat_module.AudioRAGSystem is retrieval_module.AudioRAGSystem
    assert (
        compat_module.CLAPEmbeddingSimulator
        is retrieval_module.CLAPEmbeddingSimulator
    )
    assert compat_module.StyleReference is retrieval_module.StyleReference


# 函数 `test_analysis_package_exposes_retrieval_subpackage`：自动注释模板，需补充详细说明（Google 风格）。
def test_analysis_package_exposes_retrieval_subpackage():
    import audio_agent.analysis as analysis

    assert analysis.retrieval.AudioRAGSystem is AudioRAGSystem
    assert analysis.retrieval.CLAPEmbeddingSimulator is CLAPEmbeddingSimulator
    assert analysis.retrieval.StyleReference is StyleReference


# 函数 `test_audio_rag_retrieval_basic_flow`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_rag_retrieval_basic_flow():
    rag = AudioRAGSystem(embedding_dim=4)
    reference_embedding = np.array([1.0, 0.0, 0.0, 0.0], dtype=np.float32)

    rag.add_reference_track(
        track_id="warm-1",
        title="Warm Voice",
        style_tags=["warm", "close"],
        clap_embedding=reference_embedding,
        dsp_params={"gain_db": 2.0, "eq_low_db": 1.5},
    )

    results = rag.retrieve_similar_styles(reference_embedding, top_k=1)
    assert len(results) == 1
    assert results[0][0].track_id == "warm-1"
    assert results[0][1] > 0.99

    recommendations = rag.get_style_recommendations(
        reference_embedding,
        user_prompt="更暖更贴耳",
    )
    assert recommendations["status"] == "success"
    assert recommendations["suggested_dsp_params"]["gain_db"] == 2.0
    assert recommendations["recommendations"][0]["title"] == "Warm Voice"


# 函数 `test_clap_embedding_simulator_is_seed_stable`：自动注释模板，需补充详细说明（Google 风格）。
def test_clap_embedding_simulator_is_seed_stable():
    first = CLAPEmbeddingSimulator.generate_test_embedding(dimension=8, seed=7)
    second = CLAPEmbeddingSimulator.generate_test_embedding(
        dimension=8,
        seed=7,
    )

    np.testing.assert_allclose(first, second)
    np.testing.assert_allclose(np.linalg.norm(first), 1.0, atol=1e-6)
