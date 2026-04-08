# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_audio_tune_handler_support.py
import importlib
from io import BytesIO
from typing import cast

from _pytest.monkeypatch import MonkeyPatch
from fastapi import UploadFile

from audio_agent.api.tune import handler_support as hs


# 函数 `make_upload_file`：自动注释模板，需补充详细说明（Google 风格）。
def make_upload_file(name: str = "demo.wav") -> UploadFile:
    return UploadFile(filename=name, file=BytesIO(b"audio-bytes"))


# 函数 `test_tune_telemetry_aliases_resolve_to_api_telemetry`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_telemetry_aliases_resolve_to_api_telemetry():
    telemetry = importlib.import_module("audio_agent.api.telemetry")

    assert importlib.import_module("audio_agent.api.tune.handler_support") is telemetry
    assert importlib.import_module("audio_agent.api.tune.event_facade") is telemetry
    assert importlib.import_module("audio_agent.api.tune.trace_logging") is telemetry


# 函数 `test_build_tune_query_context_normalizes_ids_and_flags`：自动注释模板，需补充详细说明（Google 风格）。
def test_build_tune_query_context_normalizes_ids_and_flags():
    ctx = hs.build_tune_query_context(
        file=make_upload_file(),
        mode="legacy",
        max_steps=7,
        min_step_ms=180,
        prompt="warm and close",
        use_llm="true",
        llm_api_key="secret",
        request_id="req-1",
        trace_id="",
    )

    assert ctx.req_id == "req-1"
    assert ctx.trc_id == "req-1"
    assert ctx.requested_mode == "legacy"
    assert ctx.resolved_mode == "agent"
    assert ctx.llm_enabled is True
    assert ctx.prompt_empty is False
    assert ctx.io_in["llm_api_key_present"] is True
    assert ctx.io_in["prompt_text_preview"] == "warm and close"


# 函数 `test_build_ab_query_context_collects_file_metadata`：自动注释模板，需补充详细说明（Google 风格）。
def test_build_ab_query_context_collects_file_metadata():
    ctx = hs.build_ab_query_context(
        before_file=make_upload_file("before.wav"),
        after_file=make_upload_file("after.wav"),
        prompt="compare presence",
        mime_type="audio/wav",
        llm_api_key="",
        request_id="",
        trace_id="trace-2",
    )

    assert ctx.trc_id == "trace-2"
    assert isinstance(ctx.req_id, str)
    assert ctx.req_id
    assert ctx.req_id != ctx.trc_id
    assert ctx.io_in["before_filename"] == "before.wav"
    assert ctx.io_in["after_filename"] == "after.wav"
    assert ctx.io_in["llm_api_key_present"] is False


# 函数 `test_build_ab_service_io_uses_preview_and_lengths`：自动注释模板，需补充详细说明（Google 风格）。
def test_build_ab_service_io_uses_preview_and_lengths():
    io_in = hs.build_ab_service_io(
        before_bytes=b"abc",
        after_bytes=b"abcdef",
        prompt="x" * 300,
        mime_type="audio/wav",
        llm_api_key="token",
    )

    assert io_in["before_bytes_len"] == 3
    assert io_in["after_bytes_len"] == 6
    assert len(io_in["prompt_preview"]) == 200
    assert io_in["llm_api_key_present"] is True


# 函数 `test_build_tune_error_summary_payload_uses_service_error_code`：自动注释模板，需补充详细说明（Google 风格）。
def test_build_tune_error_summary_payload_uses_service_error_code():
    q = hs.TuneQueryContext(
        req_id="req",
        trc_id="trace",
        requested_mode="agent",
        resolved_mode="agent",
        llm_enabled=True,
        prompt_text="demo",
        prompt_empty=False,
        endpoint_started=0.0,
        io_in={},
    )
    payload = hs.build_tune_error_summary_payload(
        q=q,
        out=hs.TuneServiceResult.from_dict(
            {
                "ok": False,
                "error": {
                    "code": "ab_judge_parse_failed",
                    "message": "bad json",
                },
                "history": [1, 2],
                "actions": [3],
                "stop_reason": "failed",
            }
        ),
    ).to_payload()

    assert payload["ok"] is False
    assert payload["error_code"] == "E_AB_JUDGE_PARSE_FAILED"
    assert payload["steps"] == 2
    assert payload["actions"] == 1
    assert payload["stop_reason"] == "failed"


# 函数 `test_tune_service_result_exposes_counts_and_raw_dict`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_service_result_exposes_counts_and_raw_dict():
    out = hs.TuneServiceResult.from_dict(
        {
            "ok": False,
            "mode": "agent",
            "history": [1, 2, 3],
            "actions": [4],
            "evaluation": {"fit": "good"},
        },
    )

    assert out.history_count == 3
    assert out.actions_count == 1
    assert out.mode == "agent"
    assert out.evaluation["fit"] == "good"
    assert out.to_dict()["history"] == [1, 2, 3]


# 函数 `test_trace_span_emits_start_and_end`：自动注释模板，需补充详细说明（Google 风格）。
def test_trace_span_emits_start_and_end(monkeypatch: MonkeyPatch):
    events = []
    trace = hs.TraceSession("req", "trace", "demo.span")

    monkeypatch.setattr(trace, "emit", lambda **kwargs: events.append(kwargs))

    monkeypatch.setattr(hs.event_facade, "summarize", lambda payload: payload)

    with hs.trace_span(
        hs.logging.getLogger("test"),
        "req",
        "trace",
        "demo.span",
        trace=cast(hs.TraceSession, trace),
        io_in={"a": 1},
        mode="agent",
    ):
        pass

    assert events[0]["stage"] == "start"
    assert events[0]["io"] == {"in": {"a": 1}}
    assert events[1]["stage"] == "end"
    assert events[1]["status"] == "ok"
