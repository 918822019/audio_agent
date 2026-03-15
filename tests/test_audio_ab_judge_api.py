import io
import wave
import numpy as np
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


def _make_test_wav_bytes(
    samplerate: int = 16000,
    duration_sec: float = 0.1,
    freq_hz: float = 220.0,
    amplitude: float = 0.05,
) -> bytes:
    frames = int(samplerate * duration_sec)
    t = np.arange(frames, dtype=np.float64) / float(samplerate)
    signal = amplitude * np.sin(2.0 * np.pi * freq_hz * t)
    pcm = np.clip(signal * 32767.0, -32768, 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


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

    before_wav = _make_test_wav_bytes(freq_hz=220.0)
    after_wav = _make_test_wav_bytes(freq_hz=330.0)

    resp = client.post(
        "/api/audio/ab_judge",
        data={
            "prompt": "更清晰更贴耳",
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


def test_audio_ab_judge_invalid_request_missing_prompt():
    before_wav = _make_test_wav_bytes(freq_hz=220.0)
    after_wav = _make_test_wav_bytes(freq_hz=330.0)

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


def test_audio_ab_judge_invalid_request_missing_audio():
    before_wav = _make_test_wav_bytes(freq_hz=220.0)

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


def test_audio_ab_judge_parse_failed(monkeypatch):
    def _raise(**kwargs):
        raise RuntimeError("ab_judge_parse_failed:bad json")

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    before_wav = _make_test_wav_bytes(freq_hz=220.0)
    after_wav = _make_test_wav_bytes(freq_hz=330.0)

    resp = client.post(
        "/api/audio/ab_judge",
        data={"prompt": "更像御姐"},
        files={
            "before_file": ("before.wav", before_wav, "audio/wav"),
            "after_file": ("after.wav", after_wav, "audio/wav"),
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

    before_wav = _make_test_wav_bytes(freq_hz=220.0)
    after_wav = _make_test_wav_bytes(freq_hz=330.0)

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
    assert data["error"]["code"] == "ab_judge_http_error"


def test_audio_ab_judge_missing_api_key(monkeypatch):
    def _raise(**kwargs):
        raise RuntimeError("ab_judge_missing_api_key")

    monkeypatch.setattr(
        server_mod.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    before_wav = _make_test_wav_bytes(freq_hz=220.0)
    after_wav = _make_test_wav_bytes(freq_hz=330.0)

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
    assert data["error"]["code"] == "ab_judge_missing_api_key"
