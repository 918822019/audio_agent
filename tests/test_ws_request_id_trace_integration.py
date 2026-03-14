import json
import io
import wave

import numpy as np
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


def _make_test_wav_bytes(
    samplerate: int = 16000,
    duration_sec: float = 0.2,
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


def _assert_std_event_shape(evt: dict):
    assert isinstance(evt.get("event_type"), str) and evt["event_type"]
    assert isinstance(evt.get("type"), str) and evt["type"] == evt["event_type"]
    assert isinstance(evt.get("ts"), float)
    assert isinstance(evt.get("request_id"), str) and evt["request_id"]
    assert isinstance(evt.get("trace_id"), str) and evt["trace_id"]
    assert isinstance(evt.get("source"), str) and evt["source"]
    assert isinstance(evt.get("payload"), dict)


def test_ws_request_id_consistency_with_decision_execute():
    client = TestClient(server_mod.app)
    request_id = "req-ws-decision-001"
    trace_id = "trace-ws-decision-001"

    with client.websocket_connect("/ws/agent") as ws:
        r = client.post(
            "/api/decision/execute",
            json={
                "request_id": request_id,
                "trace_id": trace_id,
                "name": "ws_test_action",
                "params": {"k": "v"},
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body.get("ok") is True
        assert body.get("request_id") == request_id
        assert body.get("trace_id") == trace_id

        got = []
        for _ in range(3):
            evt = ws.receive_json()
            _assert_std_event_shape(evt)
            got.append(evt)

        matched = [
            e
            for e in got
            if e.get("request_id") == request_id
            and e.get("trace_id") == trace_id
            and e.get("event_type") in {"action_started", "action_executed"}
        ]
        assert len(matched) >= 1


def test_ws_request_id_consistency_with_audio_tune_events():
    client = TestClient(server_mod.app)
    request_id = "req-ws-audio-001"
    trace_id = "trace-ws-audio-001"
    wav_bytes = _make_test_wav_bytes()

    with client.websocket_connect("/ws/agent") as ws:
        r = client.post(
            "/api/audio/tune",
            files={"file": ("demo.wav", wav_bytes, "audio/wav")},
            data={
                "mode": "agent",
                "max_steps": "1",
                "request_id": request_id,
                "trace_id": trace_id,
                "use_llm": "false",
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body.get("ok") is True
        assert body.get("request_id") == request_id
        assert body.get("trace_id") == trace_id

        tune_events = []
        for _ in range(8):
            evt = ws.receive_json()
            _assert_std_event_shape(evt)
            if evt.get("request_id") == request_id and evt.get("trace_id") == trace_id:
                if str(evt.get("event_type", "")).startswith("upload_tune_"):
                    tune_events.append(evt)

        event_types = {e["event_type"] for e in tune_events}
        assert "upload_tune_started" in event_types
        assert "upload_tune_completed" in event_types
