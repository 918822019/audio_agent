# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/integration/test_phase4_api_contract_snapshot.py
import io
import wave
import numpy as np
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


# 函数 `_make_test_wav_bytes`：自动注释模板，需补充详细说明（Google 风格）。
def _make_test_wav_bytes(
    samplerate: int = 16000,
    duration_sec: float = 0.15,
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


# 函数 `test_contract_decision_execute_error_shape_stable_when_executor_unavailable`：自动注释模板，需补充详细说明（Google 风格）。
def test_contract_decision_execute_error_shape_stable_when_executor_unavailable(monkeypatch):
    # 强制走 error 分支，验证统一错误结构契约
    monkeypatch.setattr(server_mod, "controller", object())

    resp = client.post(
        "/api/decision/execute",
        json={"name": "x", "params": {}, "request_id": "req-c-1", "trace_id": "trace-c-1"},
    )
    assert resp.status_code == 200
    body = resp.json()

    # 顶层稳定字段
    assert body.get("ok") is False
    assert body.get("request_id") == "req-c-1"
    assert body.get("trace_id") == "trace-c-1"

    # 统一错误结构
    err = body.get("error")
    assert isinstance(err, dict)
    assert set(err.keys()) == {"code", "message"}
    assert isinstance(err["code"], str) and err["code"]
    assert isinstance(err["message"], str)


# 函数 `test_contract_audio_tune_success_stable_core_fields`：自动注释模板，需补充详细说明（Google 风格）。
def test_contract_audio_tune_success_stable_core_fields():
    wav_bytes = _make_test_wav_bytes()

    resp = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "false",
            "request_id": "req-audio-c-1",
            "trace_id": "trace-audio-c-1",
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body.get("ok") is True

    stable_keys = {
        "ok",
        "request_id",
        "trace_id",
        "mode",
        "history",
        "actions",
        "tuning_profile",
        "features",
        "evaluation",
        "audio_base64",
    }
    assert stable_keys.issubset(set(body.keys()))

    assert body.get("request_id") == "req-audio-c-1"
    assert body.get("trace_id") == "trace-audio-c-1"
    assert isinstance(body.get("history"), list)
    assert isinstance(body.get("actions"), list)
    assert isinstance(body.get("tuning_profile"), dict)
    assert isinstance(body.get("features"), dict)
    assert isinstance(body.get("evaluation"), dict)
    assert isinstance(body.get("audio_base64"), str) and len(body["audio_base64"]) > 10


# 函数 `test_contract_decision_audit_stable_fields_after_execute`：自动注释模板，需补充详细说明（Google 风格）。
def test_contract_decision_audit_stable_fields_after_execute():
    # 先制造一条审计
    req_id = "req-audit-c-1"
    resp_exec = client.post(
        "/api/decision/execute",
        json={"request_id": req_id, "name": "contract_action", "params": {"k": 1}},
    )
    assert resp_exec.status_code == 200

    resp = client.get("/api/decision/audit", params={"request_id": req_id, "limit": 20})
    assert resp.status_code == 200
    body = resp.json()
    assert body.get("ok") is True
    logs = body.get("logs")
    assert isinstance(logs, list)
    assert len(logs) >= 1

    stable_log_keys = {
        "ts",
        "request_id",
        "trace_id",
        "status",
        "action",
        "attempts",
        "timeout_ms",
        "max_retries",
        "duration_ms",
        "idempotency_key",
        "reason",
        "error",
    }
    for item in logs:
        assert set(item.keys()) == stable_log_keys
