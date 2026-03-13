import io
import wave

import numpy as np
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


def _make_test_wav_bytes(
    samplerate: int = 16000,
    duration_sec: float = 0.3,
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


def test_audio_tune_upload_agent_iterates_and_returns_json():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={"mode": "agent", "max_steps": "4"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["mode"] == "agent"
    assert payload["max_steps"] == 4
    assert isinstance(payload.get("history"), list)
    assert 1 <= len(payload["history"]) <= 4
    assert payload.get("evaluation", {}).get("fit") in {"good", "warn", "bad"}
    assert isinstance(payload.get("tuning_profile"), dict)
    assert "gain_db" in payload["tuning_profile"]
    assert isinstance(payload.get("audio_base64"), str)
    assert len(payload["audio_base64"]) > 20


def test_audio_tune_upload_direct_returns_wav():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={"mode": "direct"},
    )

    assert response.status_code == 200
    assert "audio/wav" in (response.headers.get("content-type") or "")
    assert len(response.content) > 40
