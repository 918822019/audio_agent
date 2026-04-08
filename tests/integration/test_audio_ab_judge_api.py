# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/integration/test_audio_ab_judge_api.py
import base64

import pytest
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod
from tests.conftest import make_test_wav_bytes


client = TestClient(server_mod.app)


@pytest.mark.parametrize(
    "before_freq,after_freq,prompt",
    [
        (220.0, 330.0, "更清晰更贴耳"),
        (180.0, 260.0, "更有主持感"),
    ],
)
# 函数 `test_audio_ab_judge_success`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_ab_judge_success(monkeypatch, before_freq, after_freq, prompt):
    before_wav = make_test_wav_bytes(freq_hz=before_freq)
    after_wav = make_test_wav_bytes(freq_hz=after_freq)
    before_b64 = base64.b64encode(before_wav).decode("ascii")
    after_b64 = base64.b64encode(after_wav).decode("ascii")

    def _mock_llm_ab_judge_audio_pair(**kwargs):
        before_audio = kwargs.get("before_audio_base64")
        after_audio = kwargs.get("after_audio_base64")
        if before_audio == before_b64 and after_audio == after_b64:
            return {
                "winner": "after",
                "confidence": 0.91,
                "reason": "after 更符合目标",
                "scores": {"before": 0.33, "after": 0.91},
                "elapsed_ms": 111.2,
                "model": "Gemini-2.5-pro",
                "api_url": "https://modelservice.jdcloud.com/v1/messages",
            }
        if before_audio == after_b64 and after_audio == before_b64:
            return {
                "winner": "before",
                "confidence": 0.91,
                "reason": "sample_a 更符合目标",
                "scores": {"before": 0.91, "after": 0.33},
                "elapsed_ms": 111.2,
                "model": "Gemini-2.5-pro",
                "api_url": "https://modelservice.jdcloud.com/v1/messages",
            }
        return {
            "winner": "tie",
            "confidence": 0.0,
            "reason": "unknown input order",
            "scores": {"before": 0.5, "after": 0.5},
            "elapsed_ms": 111.2,
            "model": "Gemini-2.5-pro",
            "api_url": "https://modelservice.jdcloud.com/v1/messages",
        }

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _mock_llm_ab_judge_audio_pair,
    )

    resp = client.post(
        "/api/audio/ab_judge",
        data={
            "prompt": prompt,
            "mime_type": "audio/wav",
            "llm_api_key": "dummy-key",
            "request_id": "rid-ab-1",
            "trace_id": "tid-ab-1",
        },
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            "after_file": ("after.wav", after_wav, "audio/wav"),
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


# 函数 `test_audio_ab_judge_invalid_request_missing_prompt`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_ab_judge_invalid_request_missing_prompt():
    before_wav = make_test_wav_bytes(freq_hz=220.0)
    after_wav = make_test_wav_bytes(freq_hz=330.0)

    resp = client.post(
        "/api/audio/ab_judge",
        data={"prompt": ""},
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            "after_file": ("after.wav", after_wav, "audio/wav"),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error"]["code"] == "ab_judge_invalid_request"


# 函数 `test_audio_ab_judge_invalid_request_missing_audio`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_ab_judge_invalid_request_missing_audio():
    before_wav = make_test_wav_bytes(freq_hz=220.0)

    resp = client.post(
        "/api/audio/ab_judge",
        data={"prompt": "test"},
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            # 缺 after_file
        },
    )
    # FastAPI 参数校验会返回 422
    assert resp.status_code in {200, 422}
    if resp.status_code == 200:
        data = resp.json()
        assert data["ok"] is False
        assert data["error"]["code"] == "ab_judge_invalid_request"


@pytest.mark.parametrize(
    "err_msg,expected_code",
    [
        ("ab_judge_parse_failed:bad json", "ab_judge_parse_failed"),
        ("ab_judge_http_error:404", "ab_judge_http_error"),
        ("ab_judge_missing_api_key", "ab_judge_missing_api_key"),
    ],
)
# 函数 `test_audio_ab_judge_error_mapping`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_ab_judge_error_mapping(monkeypatch, err_msg, expected_code):
    def _raise(**kwargs):
        raise RuntimeError(err_msg)

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    before_wav = make_test_wav_bytes(freq_hz=220.0)
    after_wav = make_test_wav_bytes(freq_hz=330.0)

    resp = client.post(
        "/api/audio/ab_judge",
        data={"prompt": "更像主持人"},
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            "after_file": ("after.wav", after_wav, "audio/wav"),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert data["error"]["code"] == expected_code


# 函数 `test_audio_ab_judge_unknown_error_falls_back_generic`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_ab_judge_unknown_error_falls_back_generic(monkeypatch):
    def _raise(**kwargs):
        raise RuntimeError("unknown_failure")

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    before_wav = make_test_wav_bytes(freq_hz=220.0)
    after_wav = make_test_wav_bytes(freq_hz=330.0)

    resp = client.post(
        "/api/audio/ab_judge",
        data={"prompt": "更像主持人"},
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            "after_file": ("after.wav", after_wav, "audio/wav"),
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is False
    assert isinstance(data.get("error"), dict)
    assert isinstance(data["error"].get("code"), str) and data["error"]["code"]


# 函数 `test_audio_ab_judge_10_round_swap_aggregation`：自动注释模板，需补充详细说明（Google 风格）。
def test_audio_ab_judge_10_round_swap_aggregation(monkeypatch):
    before_wav = make_test_wav_bytes(freq_hz=220.0)
    after_wav = make_test_wav_bytes(freq_hz=330.0)

    call_count = {"n": 0}

    def _mock_llm_ab_judge_audio_pair(**kwargs):
        call_count["n"] += 1
        return {
            "winner": "before",
            "confidence": 0.9,
            "reason": "sample_a 高频细节更好",
            "scores": {"before": 0.9, "after": 0.1},
            "elapsed_ms": 12.0,
            "model": "Gemini-2.5-pro",
            "api_url": "https://modelservice.jdcloud.com/v1/messages",
        }

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _mock_llm_ab_judge_audio_pair,
    )

    resp = client.post(
        "/api/audio/ab_judge",
        data={
            "prompt": "更御姐，更贴耳",
            "mime_type": "audio/wav",
            "llm_api_key": "dummy-key",
            "request_id": "rid-ab-round-10",
            "trace_id": "tid-ab-round-10",
        },
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            "after_file": ("after.wav", after_wav, "audio/wav"),
        },
    )

    assert resp.status_code == 200
    data = resp.json()
    assert data["ok"] is True
    assert call_count["n"] == 10
    assert data["rounds"] == 10
    assert data["winner"] == "tie"
    assert float(data["confidence"]) == 0.5
    assert data["vote_stats"]["before"] == 5
    assert data["vote_stats"]["after"] == 5
    assert data["scores"]["before"] == 0.5
    assert data["scores"]["after"] == 0.5
