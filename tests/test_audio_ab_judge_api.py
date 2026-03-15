import json
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


def test_audio_ab_judge_success(monkeypatch):
    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        lambda **kwargs: {
            "winner": "after",
            "confidence": 0.91,
            "reason": "after 更符合目标",
            "scores": {"before": 0.33, "after": 0.91},
            "elapsed_ms": 111.2,
            "model": "Gemini-2.5-pro",
            "api_url": "https://modelservice.jdcloud.com/v1/messages",
        },
    )

    resp = client.post(
        "/api/audio/ab_judge",
        json={
            "prompt": "更清晰更贴耳",
            "before_audio_base64": "QUFB",
            "after_audio_base64": "QkJC",
            "mime_type": "audio/wav",
            "llm_api_key": "dummy-key",
            "request_id": "rid-ab-1",
            "trace_id": "tid-ab-1",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert data["request_id"] == "rid-ab-1"
    assert data["trace_id"] == "tid-ab-1"
    assert data["winner"] == "after"
    assert 0.0 <= data["confidence"] <= 1.0
    assert data["scores"]["after"] >= data["scores"]["before"]


def test_audio_ab_judge_invalid_request_missing_prompt():
    resp = client.post(
        "/api/audio/ab_judge",
        json={
            "prompt": "",
            "before_audio_base64": "AAA",
            "after_audio_base64": "BBB",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error"]["code"] == "ab_judge_invalid_request"


def test_audio_ab_judge_invalid_request_missing_audio():
    resp = client.post(
        "/api/audio/ab_judge",
        json={
            "prompt": "test",
            "before_audio_base64": "",
            "after_audio_base64": "BBB",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error"]["code"] == "ab_judge_invalid_request"


def test_audio_ab_judge_parse_failed(monkeypatch):
    def _raise(**kwargs):
        raise RuntimeError("ab_judge_parse_failed:bad json")

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    resp = client.post(
        "/api/audio/ab_judge",
        json={
            "prompt": "更像御姐",
            "before_audio_base64": "AAA",
            "after_audio_base64": "BBB",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error"]["code"] == "ab_judge_parse_failed"


def test_audio_ab_judge_http_error(monkeypatch):
    def _raise(**kwargs):
        raise RuntimeError("ab_judge_http_error:404")

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    resp = client.post(
        "/api/audio/ab_judge",
        json={
            "prompt": "更像主持人",
            "before_audio_base64": "AAA",
            "after_audio_base64": "BBB",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error"]["code"] == "ab_judge_http_error"


def test_audio_ab_judge_missing_api_key(monkeypatch):
    def _raise(**kwargs):
        raise RuntimeError("ab_judge_missing_api_key")

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    resp = client.post(
        "/api/audio/ab_judge",
        json={
            "prompt": "更像主持人",
            "before_audio_base64": "AAA",
            "after_audio_base64": "BBB",
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error"]["code"] == "ab_judge_missing_api_key"
