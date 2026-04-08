# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/integration/test_style_auto_tune_api.py
import math

from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


# 函数 `test_style_auto_tune_returns_history_and_final_config`：自动注释模板，需补充详细说明（Google 风格）。
def test_style_auto_tune_returns_history_and_final_config(monkeypatch):
    actions = []

    def fake_run_virtual_test(payload):
        amplitude = float(payload.get("amplitude", 0.1))
        avg_rms_db = 20.0 * math.log10(max(amplitude, 1e-6)) - 10.0
        return {
            "ok": True,
            "summary": {"avg_rms_db": avg_rms_db},
            "config": dict(payload),
            "iterations": [],
        }

    monkeypatch.setattr(server_mod, "_run_virtual_test", fake_run_virtual_test)
    monkeypatch.setattr(
        server_mod,
        "_record_action",
        lambda name, params: actions.append((name, params)),
    )

    response = client.post(
        "/api/styles/auto_tune",
        json={
            "style_id": "natural_chat",
            "amplitude": 0.001,
            "max_steps": 4,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["evaluation"]["fit"] == "good"
    assert len(data["history"]) >= 2
    assert data["final_config"]["amplitude"] > 0.001
    assert actions
    assert actions[0][0] == "auto_adjust_virtual_amplitude"


# 函数 `test_style_auto_tune_applies_virtual_backend`：自动注释模板，需补充详细说明（Google 风格）。
def test_style_auto_tune_applies_virtual_backend(monkeypatch):
    rebuild_calls = []
    actions = []

    monkeypatch.setattr(
        server_mod,
        "_run_virtual_test",
        lambda payload: {
            "ok": True,
            "summary": {"avg_rms_db": -40.0},
            "config": dict(payload),
            "iterations": [],
        },
    )
    monkeypatch.setattr(
        server_mod,
        "_rebuild_controller",
        lambda mode, virtual_config=None: rebuild_calls.append(
            (mode, dict(virtual_config or {}))
        ),
    )
    monkeypatch.setattr(
        server_mod,
        "_record_action",
        lambda name, params: actions.append((name, params)),
    )

    response = client.post(
        "/api/styles/auto_tune",
        json={
            "style_id": "radio_host",
            "apply_backend": True,
            "max_steps": 2,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["applied_to_backend"] is True
    assert rebuild_calls
    assert rebuild_calls[0][0] == "virtual"
    assert rebuild_calls[0][1]["amplitude"] == (data["final_config"]["amplitude"])
    assert actions[-1][0] == "apply_virtual_style_backend"


# 函数 `test_style_auto_tune_by_prompt_selects_expected_style`：自动注释模板，需补充详细说明（Google 风格）。
def test_style_auto_tune_by_prompt_selects_expected_style(monkeypatch):
    monkeypatch.setattr(
        server_mod,
        "_run_virtual_test",
        lambda payload: {
            "ok": True,
            "summary": {"avg_rms_db": -40.0},
            "config": dict(payload),
            "iterations": [],
        },
    )

    response = client.post(
        "/api/styles/auto_tune_by_prompt",
        json={
            "prompt": "我想要电台主持感，声音更稳定和专业",
            "max_steps": 2,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["prompt"]["parsed_style_id"] == "radio_host"
    assert data["style"]["id"] == "radio_host"
    assert isinstance(data["prompt"].get("llm_trace"), list)
    assert len(data["prompt"]["llm_trace"]) >= 1


# 函数 `test_style_auto_tune_by_prompt_empty_fallback`：自动注释模板，需补充详细说明（Google 风格）。
def test_style_auto_tune_by_prompt_empty_fallback(monkeypatch):
    monkeypatch.setattr(
        server_mod,
        "_run_virtual_test",
        lambda payload: {
            "ok": True,
            "summary": {"avg_rms_db": -42.0},
            "config": dict(payload),
            "iterations": [],
        },
    )

    response = client.post(
        "/api/styles/auto_tune_by_prompt",
        json={
            "prompt": "",
            "max_steps": 1,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["prompt"]["reason"] in {
        "empty_prompt_fallback",
        "no_keyword_fallback",
    }
    assert data["style"]["id"] == "natural_chat"
    assert isinstance(data["prompt"].get("llm_trace"), list)
