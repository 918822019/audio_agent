# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/integration/test_ws_request_id_trace_integration.py
import io
import wave
import time

import numpy as np
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


# 函数 `_make_test_wav_bytes`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `_reset_executor_circuit_state`：自动注释模板，需补充详细说明（Google 风格）。
def _reset_executor_circuit_state():
    decision = getattr(server_mod, "controller", None)
    executor = getattr(getattr(decision, "decision", None), "executor", None)
    if executor is None:
        return
    try:
        executor._circuit_open_until = 0.0
        executor._consecutive_failures = 0
    except Exception:
        pass


# 函数 `test_request_id_consistency_with_decision_execute_api_only`：自动注释模板，需补充详细说明（Google 风格）。
def test_request_id_consistency_with_decision_execute_api_only():
    _reset_executor_circuit_state()
    client = TestClient(server_mod.app)
    request_id = "req-ws-decision-001"
    trace_id = "trace-ws-decision-001"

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

    # 允许受全局熔断残留影响时失败，但必须保持 request_id/trace_id 一致
    assert body.get("request_id") == request_id
    assert body.get("trace_id") == trace_id
    if body.get("ok") is not True:
        err = body.get("error", {})
        assert isinstance(err, dict)
        assert "circuit_open" in str(err.get("message", "")) or "decision_execute_failed" in str(err.get("code", ""))
        # 清理后重试一次，确保正常路径仍可通过
        _reset_executor_circuit_state()
        r2 = client.post(
            "/api/decision/execute",
            json={
                "request_id": request_id,
                "trace_id": trace_id,
                "name": "ws_test_action_retry",
                "params": {"k": "v"},
            },
        )
        assert r2.status_code == 200
        body2 = r2.json()
        assert body2.get("request_id") == request_id
        assert body2.get("trace_id") == trace_id
        assert body2.get("ok") is True
    else:
        assert body.get("ok") is True

    r_audit = client.get(
        "/api/decision/audit",
        params={"request_id": request_id, "limit": 20},
    )
    assert r_audit.status_code == 200
    audit_body = r_audit.json()
    assert audit_body.get("ok") is True
    logs = audit_body.get("logs", [])
    assert len(logs) >= 1
    assert all(x.get("request_id") == request_id for x in logs)


# 函数 `test_request_id_consistency_with_audio_tune_api_only`：自动注释模板，需补充详细说明（Google 风格）。
def test_request_id_consistency_with_audio_tune_api_only():
    client = TestClient(server_mod.app)
    request_id = "req-ws-audio-001"
    trace_id = "trace-ws-audio-001"
    wav_bytes = _make_test_wav_bytes()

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
