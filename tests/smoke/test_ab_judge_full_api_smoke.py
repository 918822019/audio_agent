# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/smoke/test_ab_judge_full_api_smoke.py
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod
from tests.conftest import make_test_wav_bytes


client = TestClient(server_mod.app)


# 函数 `test_ab_judge_full_api_smoke`：自动注释模板，需补充详细说明（Google 风格）。
def test_ab_judge_full_api_smoke(monkeypatch):
    # 避免依赖外部真实 LLM，mock 出稳定返回，专注验证接口链路完整性
    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        lambda **kwargs: {
            "winner": "after",
            "confidence": 0.93,
            "reason": "after 更符合目标",
            "scores": {"before": 0.35, "after": 0.93},
            "elapsed_ms": 88.6,
            "model": "Gemini-2.5-pro",
            "api_url": "https://modelservice.jdcloud.com/v1/messages",
        },
    )

    before_wav = make_test_wav_bytes(duration_sec=0.08, freq_hz=220.0)
    after_wav = make_test_wav_bytes(duration_sec=0.08, freq_hz=330.0)

    resp = client.post(
        "/api/audio/ab_judge",
        data={
            "prompt": "更有御姐气场，更稳重贴耳",
            "mime_type": "audio/wav",
            "request_id": "req-full-smoke-1",
            "trace_id": "trace-full-smoke-1",
        },
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            "after_file": ("after.wav", after_wav, "audio/wav"),
        },
    )

    assert resp.status_code == 200
    body = resp.json()

    # 顶层成功契约
    assert body.get("ok") is True
    assert body.get("request_id") == "req-full-smoke-1"
    assert body.get("trace_id") == "trace-full-smoke-1"

    # 核心业务字段
    assert body.get("winner") in {"before", "after", "tie"}
    assert isinstance(body.get("confidence"), (int, float))
    assert 0.0 <= float(body.get("confidence")) <= 1.0
    assert isinstance(body.get("reason"), str)
    assert isinstance(body.get("scores"), dict)
    assert "before" in body["scores"]
    assert "after" in body["scores"]

    # 扩展可观测字段
    assert "elapsed_ms" in body
    assert "model" in body
    assert "api_url" in body
