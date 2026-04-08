# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/integration/test_mic_auto_tune_api.py
from typing import Any

from fastapi.testclient import TestClient
from _pytest.monkeypatch import MonkeyPatch

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


# 函数 `_fake_mic_result`：自动注释模板，需补充详细说明（Google 风格）。
def _fake_mic_result(avg_rms: float, avg_peak: float) -> dict[str, Any]:
    return {
        "ok": True,
        "summary": {
            "avg_rms_db": avg_rms,
            "avg_peak_db": avg_peak,
        },
        "iterations": [
            {
                "rms_db": avg_rms,
                "peak_db": avg_peak,
                "bands_db": {
                    "30-150Hz": -44.0,
                    "150-500Hz": -50.0,
                    "500-5000Hz": -52.0,
                },
            }
        ],
    }


# 函数 `test_mic_auto_tune_adjusts_profile`：自动注释模板，需补充详细说明（Google 风格）。
def test_mic_auto_tune_adjusts_profile(monkeypatch: MonkeyPatch):
    responses: list[dict[str, Any]] = [
        _fake_mic_result(avg_rms=-68.0, avg_peak=-38.0),
        _fake_mic_result(avg_rms=-62.0, avg_peak=-34.0),
        _fake_mic_result(avg_rms=-56.0, avg_peak=-30.0),
    ]

    def fake_run_mic_test(_payload: dict[str, Any]) -> dict[str, Any]:
        if responses:
            return responses.pop(0)
        return _fake_mic_result(avg_rms=-56.0, avg_peak=-30.0)

    def fake_record_action(name: str, params: dict[str, Any]) -> None:
        actions.append((name, params))

    actions: list[tuple[str, dict[str, Any]]] = []
    monkeypatch.setattr(server_mod, "_run_mic_test", fake_run_mic_test)
    monkeypatch.setattr(
        server_mod,
        "_record_action",
        fake_record_action,
    )

    response = client.post(
        "/api/hardware/mic_auto_tune",
        json={
            "style_id": "radio_host",
            "max_steps": 4,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["evaluation"]["fit"] in {"good", "warn"}
    assert len(data["history"]) >= 1
    assert data["tuning_profile"]["gain_db"] >= 0.0
    assert isinstance(actions, list)


# 函数 `test_mic_auto_tune_by_prompt_returns_prompt_parse`：自动注释模板，需补充详细说明（Google 风格）。
def test_mic_auto_tune_by_prompt_returns_prompt_parse(
    monkeypatch: MonkeyPatch,
):
    def fake_run_mic_once(_payload: dict[str, Any]) -> dict[str, Any]:
        return _fake_mic_result(avg_rms=-58.0, avg_peak=-34.0)

    monkeypatch.setattr(
        server_mod,
        "_run_mic_test",
        fake_run_mic_once,
    )

    response = client.post(
        "/api/hardware/mic_auto_tune_by_prompt",
        json={
            "prompt": "我想做电台主持风格，稳定而专业",
            "max_steps": 2,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["prompt"]["parsed_style_id"] == "radio_host"
    assert isinstance(data["prompt"].get("llm_trace"), list)
    assert len(data["prompt"]["llm_trace"]) >= 1
    assert data["style"]["id"] == "radio_host"


# 函数 `test_mic_auto_tune_from_wav`：自动注释模板，需补充详细说明（Google 风格）。
def test_mic_auto_tune_from_wav(monkeypatch: MonkeyPatch):
    def fake_run_wav_once(_payload: dict[str, Any]) -> dict[str, Any]:
        return _fake_mic_result(avg_rms=-57.0, avg_peak=-33.0)

    monkeypatch.setattr(
        server_mod,
        "_run_wav_mic_test",
        fake_run_wav_once,
    )

    response = client.post(
        "/api/hardware/mic_auto_tune_from_wav",
        json={
            "wav_path": "/tmp/fake.wav",
            "style_id": "clear_bright",
            "max_steps": 2,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["style"]["id"] == "clear_bright"


# 函数 `test_mic_auto_tune_from_wav_by_prompt`：自动注释模板，需补充详细说明（Google 风格）。
def test_mic_auto_tune_from_wav_by_prompt(monkeypatch: MonkeyPatch):
    def fake_run_wav_once(_payload: dict[str, Any]) -> dict[str, Any]:
        return _fake_mic_result(avg_rms=-56.0, avg_peak=-32.0)

    monkeypatch.setattr(
        server_mod,
        "_run_wav_mic_test",
        fake_run_wav_once,
    )

    response = client.post(
        "/api/hardware/mic_auto_tune_from_wav_by_prompt",
        json={
            "wav_path": "/tmp/fake.wav",
            "prompt": "我想要主持人电台感，稳定、专业",
            "max_steps": 2,
            "loops": 1,
            "frames_per_block": 256,
        },
    )

    assert response.status_code == 200
    data = response.json()
    assert data["ok"] is True
    assert data["prompt"]["parsed_style_id"] == "radio_host"
