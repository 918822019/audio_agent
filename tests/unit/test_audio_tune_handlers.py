# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_audio_tune_handlers.py
import importlib
from io import BytesIO

import pytest
from _pytest.monkeypatch import MonkeyPatch
from fastapi import UploadFile

from audio_agent.api import audio_tune_handlers as legacy_handlers
from audio_agent.api.routes import audio_tune as handlers
from audio_agent.api.routes import audio_tune_handlers as route_handlers_shim
from audio_agent.api.tune import handler_support
from audio_agent.api.tune.models import TuneServiceResult


# 函数 `make_upload_file`：自动注释模板，需补充详细说明（Google 风格）。
def make_upload_file(name: str = "demo.wav") -> UploadFile:
    return UploadFile(filename=name, file=BytesIO(b"audio-bytes"))


# 函数 `test_audio_tune_handlers_shim_exports_match_canonical`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_audio_tune_handlers_shim_exports_match_canonical():
    assert (
        importlib.import_module("audio_agent.api.routes.audio_tune_handlers")
        is handlers
    )
    assert (
        legacy_handlers.handle_audio_tune_endpoint
        is handlers.handle_audio_tune_endpoint
    )
    assert (
        legacy_handlers.handle_audio_ab_judge_endpoint
        is handlers.handle_audio_ab_judge_endpoint
    )
    assert (
        route_handlers_shim.handle_audio_tune_endpoint
        is handlers.handle_audio_tune_endpoint
    )
    assert (
        route_handlers_shim.handle_audio_ab_judge_endpoint
        is handlers.handle_audio_ab_judge_endpoint
    )


# 函数 `test_handler_support_legacy_exports_match_canonical`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.compat
def test_handler_support_legacy_exports_match_canonical():
    assert handler_support.build_tune_query_context is handlers.build_tune_query_context
    assert handler_support.handle_ab_exception is handlers.handle_ab_exception


# 函数 `test_handle_audio_tune_endpoint_success`：自动注释模板，需补充详细说明（Google 风格）。
def test_handle_audio_tune_endpoint_success(monkeypatch: MonkeyPatch):
    monkeypatch.setattr(
        handlers.event_facade,
        "set_context",
        lambda *args: None,
    )
    monkeypatch.setattr(
        handlers.event_facade,
        "clear_context",
        lambda: None,
    )
    monkeypatch.setattr(
        handlers.event_facade,
        "summarize",
        lambda payload: payload,
    )
    monkeypatch.setattr(
        handlers, "emit_tune_final_summary_trace", lambda **kwargs: None
    )
    monkeypatch.setattr(
        handlers,
        "emit_tune_chain_summary",
        lambda **kwargs: None,
    )
    monkeypatch.setattr(
        handlers,
        "_run_tune_service",
        lambda **kwargs: TuneServiceResult.from_dict(
            {
                "ok": True,
                "history": [1],
                "actions": [2],
                "mode": "agent",
            }
        ),
    )

    out = handlers.handle_audio_tune_endpoint(
        file=make_upload_file(),
        mode="agent",
        max_steps=3,
        min_step_ms=100,
        prompt="hello",
        use_llm="true",
        llm_api_key="",
        request_id="req-1",
        trace_id="trace-1",
    )

    assert out["ok"] is True
    assert out["mode"] == "agent"


# 函数 `test_handle_audio_ab_judge_endpoint_exception`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.asyncio
async def test_handle_audio_ab_judge_endpoint_exception(
    monkeypatch: MonkeyPatch,
):
    monkeypatch.setattr(
        handlers.event_facade,
        "set_context",
        lambda *args: None,
    )
    monkeypatch.setattr(
        handlers.event_facade,
        "clear_context",
        lambda: None,
    )
    monkeypatch.setattr(
        handlers,
        "handle_ab_exception",
        lambda **kwargs: {"ok": False, "error": {"code": "ab_judge_failed"}},
    )

    def _raise(**kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr(handlers.tune_service, "make_ab_judge_result", _raise)

    out = await handlers.handle_audio_ab_judge_endpoint(
        before_file=make_upload_file("before.wav"),
        after_file=make_upload_file("after.wav"),
        prompt="compare",
        mime_type="audio/wav",
        llm_api_key="",
        request_id="req-2",
        trace_id="trace-2",
    )

    assert out["ok"] is False
    assert out["error"]["code"] == "ab_judge_failed"
