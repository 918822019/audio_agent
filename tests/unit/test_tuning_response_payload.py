# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tuning_response_payload.py
import importlib

import pytest

from audio_agent.api.services import tuning as tuning_pkg
from audio_agent.api.services import tuning_llm
from audio_agent.api.services.tuning import response_payload


# 函数 `test_response_payload_alias_resolves_to_tuning_package`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_response_payload_alias_resolves_to_tuning_package():
    assert (
        importlib.import_module("audio_agent.api.services.tuning.response_payload")
        is tuning_pkg
    )


# 函数 `test_build_error_out_delegates_to_tuning_llm`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_build_error_out_delegates_to_tuning_llm(monkeypatch):
    sentinel = {"ok": False, "error": {"code": "x"}}

    monkeypatch.setattr(
        tuning_llm,
        "_build_error_out",
        lambda **kwargs: sentinel,
    )

    out = response_payload.build_error_out(
        request_id="req-1",
        trace_id="trace-1",
        code="x",
        message="boom",
    )

    assert out is sentinel


# 函数 `test_build_agent_tune_success_out_delegates_to_tuning_llm`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_build_agent_tune_success_out_delegates_to_tuning_llm(monkeypatch):
    sentinel = {"ok": True, "mode": "agent"}

    monkeypatch.setattr(
        tuning_llm,
        "_build_agent_tune_success_out",
        lambda **kwargs: sentinel,
    )

    out = response_payload.build_agent_tune_success_out(
        result={"applied_audio": []},
        sr=16000,
        request_id="req-1",
        trace_id="trace-1",
        requested_mode="agent",
        resolved_mode="agent",
        llm_enabled=True,
        api_key_for_step="",
        prompt_text="",
        parsed_prompt={},
        style_id="natural_chat",
        target_center=-47.0,
        max_steps=3,
        min_step_ms=120,
        total_elapsed=1.5,
    )

    assert out is sentinel
