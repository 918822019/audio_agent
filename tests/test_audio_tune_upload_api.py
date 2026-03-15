import io
import os
import wave
import json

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
    assert isinstance(payload.get("request_id"), str) and payload["request_id"]
    assert isinstance(payload.get("trace_id"), str) and payload["trace_id"]
    # verify ReAct thought fields exist in history
    for h in payload["history"]:
        assert "thought" in h
        assert "llm_used" in h
        assert isinstance(h["thought"], str)
        assert isinstance(h["llm_used"], bool)
        assert "step_elapsed_ms" in h
        assert isinstance(h["step_elapsed_ms"], (int, float))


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


def test_audio_tune_agent_numeric_fallback_has_thought():
    """use_llm=false 时每步应使用数值公式，llm_used=False，thought 非空。"""
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "4",
            "use_llm": "false",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["mode"] == "agent"
    for h in payload.get("history", []):
        assert h["llm_used"] is False
        assert len(h["thought"]) > 0
    for a in payload.get("actions", []):
        if a["action"] in {
            "update_profile",
            "stop_no_profile_change",
            "stop_profile_limit_reached",
        }:
            assert a.get("llm_used") is False


def test_audio_tune_agent_llm_response_with_fenced_json_is_parsed(monkeypatch):
    wav_bytes = _make_test_wav_bytes(amplitude=0.2)

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            payload = {
                "choices": [
                    {
                        "message": {
                            "content": (
                                "先给结论，再给JSON。\\n"
                                "```json\\n"
                                '{"thought":"提高响度并稍增压缩",'
                                '"gain_db":2.5,"compressor_ratio":2.4,'
                                '"compressor_threshold_db":-19.0,'
                                '"eq_low_db":0.3,"eq_presence_db":0.5}\\n'
                                "```\\n"
                                "完成。"
                            )
                        }
                    }
                ]
            }
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        server_mod.audio_tune.urllib.request,
        "urlopen",
        lambda *args, **kwargs: _FakeResp(),
    )

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "true",
            "llm_api_key": "dummy-key",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["mode"] == "agent"
    assert len(payload.get("history", [])) >= 1
    assert payload["history"][0]["llm_used"] is True
    assert "提高响度" in payload["history"][0]["thought"]


def test_audio_tune_agent_llm_direct_json_body_is_parsed(monkeypatch):
    wav_bytes = _make_test_wav_bytes(amplitude=0.2)

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            payload = {
                "thought": "直接 JSON 响应体",
                "gain_db": 1.8,
                "compressor_ratio": 2.2,
                "compressor_threshold_db": -20.0,
                "eq_low_db": 0.0,
                "eq_presence_db": 0.4,
            }
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        server_mod.audio_tune.urllib.request,
        "urlopen",
        lambda *args, **kwargs: _FakeResp(),
    )

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "true",
            "llm_api_key": "dummy-key",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["history"][0]["llm_used"] is True
    assert payload["history"][0]["thought"] == "直接 JSON 响应体"


def test_audio_tune_agent_llm_plain_text_kv_is_parsed(monkeypatch):
    wav_bytes = _make_test_wav_bytes(amplitude=0.2)

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            payload = {
                "choices": [
                    {
                        "message": {
                            "content": (
                                "Thought: 需要提高响度并稍微增强压缩\n"
                                "gain_db: 2.1\n"
                                "compressor_ratio: 2.5\n"
                                "compressor_threshold_db: -20\n"
                                "eq_low_db: 0.2\n"
                                "eq_presence_db: 0.6"
                            )
                        }
                    }
                ]
            }
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        server_mod.audio_tune.urllib.request,
        "urlopen",
        lambda *args, **kwargs: _FakeResp(),
    )

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "true",
            "llm_api_key": "dummy-key",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["history"][0]["llm_used"] is True
    assert "提高响度" in payload["history"][0]["thought"]


def test_audio_tune_agent_llm_parse_fail_exposes_preview(monkeypatch):
    wav_bytes = _make_test_wav_bytes(amplitude=0.2)

    class _FakeResp:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, tb):
            return False

        def read(self):
            payload = {
                "choices": [
                    {"message": {"content": "这是一段普通说明文字，没有可提取参数。"}}
                ]
            }
            return json.dumps(payload).encode("utf-8")

    monkeypatch.setattr(
        server_mod.audio_tune.urllib.request,
        "urlopen",
        lambda *args, **kwargs: _FakeResp(),
    )

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "true",
            "llm_api_key": "dummy-key",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload["history"][0]["llm_used"] is False
    assert "原始返回预览" in payload["history"][0]["thought"]
    assert "普通说明文字" in payload["history"][0]["thought"]


def _make_llm_resp(content_str: str) -> object:
    class _Resp:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return json.dumps(
                {"choices": [{"message": {"content": content_str}}]}
            ).encode("utf-8")

    return _Resp()


def test_audio_tune_agent_tool_adjust_gain_is_routed(monkeypatch):
    wav_bytes = _make_test_wav_bytes(amplitude=0.02)

    llm_reply = json.dumps(
        {
            "thought": "响度偏低，仅调增益即可",
            "tool": "adjust_gain",
            "args": {"gain_db": 4.0},
        }
    )
    monkeypatch.setattr(
        server_mod.audio_tune.urllib.request,
        "urlopen",
        lambda *a, **kw: _make_llm_resp(llm_reply),
    )

    resp = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "true",
            "llm_api_key": "key",
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["ok"] is True
    assert payload["history"][0]["llm_used"] is True
    action_entry = next((a for a in payload.get("actions", []) if a["step"] == 1), None)
    assert action_entry is not None
    assert action_entry.get("tool") == "adjust_gain"


def test_audio_tune_agent_tool_finish_stops_early(monkeypatch):
    wav_bytes = _make_test_wav_bytes(amplitude=0.05)

    llm_reply = json.dumps(
        {
            "thought": "当前音频已达目标响度，无需继续调整",
            "tool": "finish",
            "args": {"reason": "目标已达成"},
        }
    )
    monkeypatch.setattr(
        server_mod.audio_tune.urllib.request,
        "urlopen",
        lambda *a, **kw: _make_llm_resp(llm_reply),
    )

    resp = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "5",
            "use_llm": "true",
            "llm_api_key": "key",
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["ok"] is True
    assert len(payload["history"]) == 1
    stop_action = payload["actions"][-1]
    assert stop_action["action"] == "stop_llm_finish"
    assert stop_action.get("tool") == "finish"


def test_audio_tune_agent_old_format_compat_no_tool_field(monkeypatch):
    wav_bytes = _make_test_wav_bytes(amplitude=0.2)

    llm_reply = json.dumps(
        {
            "thought": "兼容旧格式",
            "gain_db": 2.0,
            "compressor_ratio": 2.5,
            "compressor_threshold_db": -20.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.3,
        }
    )
    monkeypatch.setattr(
        server_mod.audio_tune.urllib.request,
        "urlopen",
        lambda *a, **kw: _make_llm_resp(llm_reply),
    )

    resp = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "true",
            "llm_api_key": "key",
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["ok"] is True
    assert payload["history"][0]["llm_used"] is True
    assert "兼容旧格式" in payload["history"][0]["thought"]
    action_entry = next((a for a in payload.get("actions", []) if a["step"] == 1), None)
    if action_entry:
        assert action_entry.get("tool") == "adjust_all"


def test_audio_tune_request_id_and_trace_id_passthrough():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "2",
            "request_id": "req-audio-001",
            "trace_id": "trace-audio-001",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["ok"] is True
    assert payload.get("request_id") == "req-audio-001"
    assert payload.get("trace_id") == "trace-audio-001"


def test_audio_tune_history_actions_step_consistency():
    wav_bytes = _make_test_wav_bytes()

    response = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "4",
            "use_llm": "false",
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload.get("ok") is True

    history = payload.get("history", [])
    actions = payload.get("actions", [])
    assert isinstance(history, list)
    assert isinstance(actions, list)

    history_steps = {h.get("step") for h in history if isinstance(h, dict)}
    for a in actions:
        if isinstance(a, dict) and "step" in a:
            assert a["step"] in history_steps

    for h in history:
        ev = h.get("evaluation", {})
        assert isinstance(ev, dict)
        assert "fit" in ev
        assert ev["fit"] in {"good", "warn", "bad"}
        if ev.get("error_db") is not None:
            assert isinstance(ev["error_db"], (int, float))


def test_audio_tune_auto_judge_success_returns_in_payload(monkeypatch):
    wav_bytes = _make_test_wav_bytes()

    monkeypatch.setattr(
        server_mod.audio_tune.llm_adapter,
        "llm_ab_judge_audio_pair",
        lambda **kwargs: {
            "winner": "after",
            "confidence": 0.88,
            "reason": "after 更符合目标",
            "scores": {"before": 0.42, "after": 0.88},
            "elapsed_ms": 123.4,
            "model": "Gemini-2.5-pro",
            "api_url": "https://modelservice.jdcloud.com/v1/messages",
        },
    )

    resp = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "false",
            "prompt": "更清晰更有主持感",
            "llm_api_key": "dummy-key",
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload.get("ok") is True
    assert isinstance(payload.get("auto_judge"), dict)
    auto = payload["auto_judge"]
    assert auto.get("enabled") is True
    assert auto.get("ok") is True
    assert auto.get("winner") == "after"
    assert auto.get("scores", {}).get("after") >= auto.get("scores", {}).get("before")


def test_audio_tune_auto_judge_prompt_empty_is_skipped():
    wav_bytes = _make_test_wav_bytes()

    resp = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "false",
            "prompt": "",
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload.get("ok") is True
    auto = payload.get("auto_judge", {})
    assert auto.get("enabled") is False
    assert auto.get("ok") is False
    assert auto.get("error_code") == "ab_judge_prompt_empty"


def test_audio_tune_auto_judge_failure_returns_error_code(monkeypatch):
    wav_bytes = _make_test_wav_bytes()

    def _raise(**kwargs):
        raise RuntimeError("ab_judge_parse_failed:bad json")

    monkeypatch.setattr(
        server_mod.audio_tune.llm_adapter,
        "llm_ab_judge_audio_pair",
        _raise,
    )

    resp = client.post(
        "/api/audio/tune",
        files={"file": ("demo.wav", wav_bytes, "audio/wav")},
        data={
            "mode": "agent",
            "max_steps": "1",
            "use_llm": "false",
            "prompt": "更像御姐",
        },
    )
    assert resp.status_code == 200
    payload = resp.json()
    assert payload.get("ok") is True
    auto = payload.get("auto_judge", {})
    assert auto.get("enabled") is True
    assert auto.get("ok") is False
    assert auto.get("error_code") == "ab_judge_parse_failed"
