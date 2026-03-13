import io
import os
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
    assert payload.get("request", {}).get("resolved_mode") == "agent"
    assert isinstance(payload.get("history"), list)
    assert 1 <= len(payload["history"]) <= 4
    assert payload.get("evaluation", {}).get("fit") in {"good", "warn", "bad"}
    assert isinstance(payload.get("tuning_profile"), dict)
    assert "gain_db" in payload["tuning_profile"]
    assert isinstance(payload.get("audio_base64"), str)
    assert len(payload["audio_base64"]) > 20


def test_audio_tune_upload_without_mode_defaults_to_agent():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={"max_steps": "3"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["mode"] == "agent"
    assert payload.get("request", {}).get("requested_mode") == "agent"
    assert payload.get("request", {}).get("resolved_mode") == "agent"
    assert isinstance(payload.get("history"), list)
    assert 1 <= len(payload["history"]) <= 3


def test_audio_tune_upload_direct_is_overridden_to_agent():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={"mode": "direct", "max_steps": "3"},
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["mode"] == "agent"
    assert payload.get("request", {}).get("requested_mode") == "direct"
    assert payload.get("request", {}).get("resolved_mode") == "agent"
    assert isinstance(payload.get("history"), list)
    assert 1 <= len(payload["history"]) <= 3


def test_audio_tune_upload_agent_with_prompt_returns_prompt_parse():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "4",
            "prompt": "电台主持感，清晰稳定",
            "use_llm": "false",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["mode"] == "agent"
    assert payload.get("request", {}).get("prompt_empty") is False
    assert payload.get("prompt", {}).get("parsed_style_id") in {
        "radio_host",
        "clear_bright",
    }
    assert isinstance(payload.get("prompt", {}).get("llm_trace"), list)


def test_audio_tune_upload_prompt_yujie_hits_warm_or_radio_without_llm():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "4",
            "prompt": "御姐音一些",
            "use_llm": "false",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload.get("prompt", {}).get("parsed_style_id") in {
        "warm_close",
        "radio_host",
    }
    assert payload.get("prompt", {}).get("reason") == "keyword_match"


def test_audio_tune_upload_llm_missing_key_reason_is_explicit():
    wav_bytes = _make_test_wav_bytes()

    old_llm = os.environ.pop("LLM_API_KEY", None)
    old_openai = os.environ.pop("OPENAI_API_KEY", None)
    try:
        response = client.post(
            "/api/audio/tune",
            files={"file": ("demo.wav", wav_bytes, "audio/wav")},
            data={
                "mode": "agent",
                "max_steps": "3",
                "prompt": "御姐音一些",
                "use_llm": "true",
            },
        )
    finally:
        if old_llm is not None:
            os.environ["LLM_API_KEY"] = old_llm
        if old_openai is not None:
            os.environ["OPENAI_API_KEY"] = old_openai

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload.get("prompt", {}).get("reason") in {
        "missing_api_key_or_empty_prompt",
        "llm_exception_fallback",
        "keyword_match",
    }
