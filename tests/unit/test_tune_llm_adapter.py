# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_tune_llm_adapter.py
import importlib
import io
import json
import urllib.error

import audio_agent.api.llm as legacy_llm_api
import audio_agent.llm as llm_api

from audio_agent.api.tune import llm_adapter


tuning_llm_adapter = importlib.import_module("audio_agent.llm.tuning.adapter")
tuning_prompt_parse = importlib.import_module("audio_agent.llm.tuning.prompt_parse")


_TEST_AGENT_TOOLS = {
    "adjust_gain": {
        "description": "仅增益",
        "params": {"gain_db": "float"},
    },
    "adjust_all": {
        "description": "全部参数",
        "params": {"gain_db": "float"},
    },
    "finish": {
        "description": "结束",
        "params": {"reason": "string"},
    },
}


# 类 `_FakeHTTPResponse`：自动注释模板，需补充详细说明（Google 风格）。
class _FakeHTTPResponse:
    def __init__(self, body: str):
        self._body = body

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False

    def read(self):
        return self._body.encode("utf-8")


# 函数 `test_api_llm_shim_exports_match_canonical`：自动注释模板，需补充详细说明（Google 风格）。
def test_api_llm_shim_exports_match_canonical():
    assert (
        legacy_llm_api.extract_llm_message_content
        is llm_api.extract_llm_message_content
    )
    assert legacy_llm_api.post_json_with_retry is llm_api.post_json_with_retry


# 函数 `test_tune_llm_parse_http_alias_resolves_to_canonical_llm`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_llm_parse_http_alias_resolves_to_canonical_llm():
    module = importlib.import_module("audio_agent.api.tune.llm_parse_http")
    assert module is llm_api


# 函数 `test_tune_llm_adapter_alias_resolves_to_canonical_module`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_llm_adapter_alias_resolves_to_canonical_module():
    assert (
        importlib.import_module("audio_agent.api.services.tuning.llm.adapter")
        is tuning_llm_adapter
    )
    assert (
        importlib.import_module("audio_agent.api.tune.llm_adapter")
        is tuning_llm_adapter
    )


# 函数 `test_tune_tools_alias_resolves_to_services_tuning_tools_module`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_tools_alias_resolves_to_services_tuning_tools_module():
    assert importlib.import_module(
        "audio_agent.api.tune.tools"
    ) is importlib.import_module("audio_agent.api.services.tuning.tools.agent_tools")


# 函数 `test_tuning_tool_calling_alias_resolves_to_tools_module`：自动注释模板，需补充详细说明（Google 风格）。
def test_tuning_tool_calling_alias_resolves_to_tools_module():
    assert importlib.import_module(
        "audio_agent.api.services.tuning.tool_calling"
    ) is importlib.import_module("audio_agent.api.services.tuning.tools.tool_calling")


# 函数 `test_services_tool_calling_alias_resolves_to_tools_module`：自动注释模板，需补充详细说明（Google 风格）。
def test_services_tool_calling_alias_resolves_to_tools_module():
    assert importlib.import_module(
        "audio_agent.api.services.tool_calling"
    ) is importlib.import_module("audio_agent.api.services.tuning.tools.tool_calling")


# 函数 `test_tuning_prompt_parse_alias_resolves_to_llm_prompt_module`：自动注释模板，需补充详细说明（Google 风格）。
def test_tuning_prompt_parse_alias_resolves_to_llm_prompt_module():
    assert (
        importlib.import_module("audio_agent.api.services.tuning.prompt_parse_service")
        is tuning_prompt_parse
    )
    assert (
        importlib.import_module("audio_agent.api.services.tuning.llm.prompt_parse")
        is tuning_prompt_parse
    )


# 函数 `test_tune_response_builder_alias_resolves_to_services_tuning_module`：自动注释模板，需补充详细说明（Google 风格）。
def test_tune_response_builder_alias_resolves_to_services_tuning_module():
    assert importlib.import_module(
        "audio_agent.api.tune.response_builder"
    ) is importlib.import_module("audio_agent.api.services.tuning.response_builder")


# 函数 `test_parse_llm_json_object_from_fenced_json`：自动注释模板，需补充详细说明（Google 风格）。
def test_parse_llm_json_object_from_fenced_json():
    content = """
前置说明
```json
{"thought":"提高响度","tool":"adjust_gain","args":{"gain_db":2.5}}
```
后置说明
"""
    parsed = llm_adapter.parse_llm_json_object(content)
    assert parsed["tool"] == "adjust_gain"
    assert parsed["args"]["gain_db"] == 2.5


# 函数 `test_extract_llm_message_content_from_direct_json_body`：自动注释模板，需补充详细说明（Google 风格）。
def test_extract_llm_message_content_from_direct_json_body():
    body = json.dumps(
        {
            "thought": "直接JSON",
            "tool": "adjust_all",
            "args": {"gain_db": 1.2},
        },
        ensure_ascii=False,
    )
    content = llm_adapter.extract_llm_message_content(body)
    parsed = llm_adapter.parse_llm_json_object(content)
    assert parsed["thought"] == "直接JSON"
    assert parsed["args"]["gain_db"] == 1.2


# 函数 `test_parse_llm_profile_from_text_kv`：自动注释模板，需补充详细说明（Google 风格）。
def test_parse_llm_profile_from_text_kv():
    text = (
        "Thought: 需要提升响度\n"
        "gain_db: 2.1\n"
        "compressor_ratio: 2.5\n"
        "compressor_threshold_db: -20\n"
        "eq_low_db: 0.2\n"
        "eq_presence_db: 0.6\n"
    )
    parsed = llm_adapter.parse_llm_profile_from_text(text)
    assert isinstance(parsed, dict)
    assert parsed["gain_db"] == 2.1
    assert parsed["compressor_ratio"] == 2.5
    assert parsed["compressor_threshold_db"] == -20.0


# 函数 `test_llm_step_agent_profile_non_json_fallback_has_error_code`：自动注释模板，需补充详细说明（Google 风格）。
def test_llm_step_agent_profile_non_json_fallback_has_error_code(monkeypatch):
    def _fake_urlopen(*args, **kwargs):
        payload = {
            "choices": [{"message": {"content": "这是一段无法解析参数的普通文本"}}]
        }
        return _FakeHTTPResponse(json.dumps(payload, ensure_ascii=False))

    monkeypatch.setattr(
        llm_adapter.urllib.request,
        "urlopen",
        _fake_urlopen,
    )

    def _numeric_step(profile, features, target_center_db):
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 1.0
        return out

    result = llm_adapter.llm_step_agent_profile(
        profile={
            "gain_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -18.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
        features={
            "avg_rms_db": -55.0,
            "peak_db": -20.0,
            "dynamic_span_db": 12.0,
            "bands": {},
        },
        target_center_db=-47.0,
        style_id="natural_chat",
        history=[],
        agent_tools=_TEST_AGENT_TOOLS,
        execute_tool_fn=lambda tool_name, tool_args, profile: dict(profile),
        numeric_step_fn=_numeric_step,
        api_key_override="dummy-key",
    )

    assert result["llm_used"] is False
    assert result["error_code"] == "llm_parse_failed"
    assert result["next_profile"]["gain_db"] == 1.0


# 函数 `test_llm_parse_prompt_missing_api_key_fallback`：自动注释模板，需补充详细说明（Google 风格）。
def test_llm_parse_prompt_missing_api_key_fallback():
    out = llm_adapter.llm_parse_prompt(
        "我想要更自然聊天",
        style_target_center_db={"natural_chat": -47.0},
        style_fallback_fn=lambda prompt: {
            "style_id": "natural_chat",
            "confidence": 0.0,
            "reason": "keyword_fallback",
            "matched": [],
            "scores": {},
            "llm_trace": [
                {
                    "attempted": False,
                    "source": "keyword_fallback",
                    "reason": "init",
                    "elapsed_ms": 0.0,
                }
            ],
        },
        api_key_override="",
    )
    assert out["style_id"] == "natural_chat"
    assert out["reason"] == "missing_api_key_or_empty_prompt"
    assert isinstance(out.get("llm_trace"), list)
    assert len(out["llm_trace"]) >= 1


# 函数 `test_llm_parse_prompt_http_error_fallback`：自动注释模板，需补充详细说明（Google 风格）。
def test_llm_parse_prompt_http_error_fallback(monkeypatch):
    def _raise_http_error(*args, **kwargs):
        raise urllib.error.HTTPError(
            url="http://test",
            code=429,
            msg="Too Many Requests",
            hdrs=None,
            fp=io.BytesIO(b"rate limit"),
        )

    monkeypatch.setattr(
        llm_adapter.urllib.request,
        "urlopen",
        _raise_http_error,
    )

    out = llm_adapter.llm_parse_prompt(
        "电台主持风格",
        style_target_center_db={"radio_host": -42.0, "natural_chat": -47.0},
        style_fallback_fn=lambda prompt: {
            "style_id": "radio_host",
            "confidence": 0.3,
            "reason": "keyword_match",
            "matched": [{"style_id": "radio_host", "keyword": "电台"}],
            "scores": {"radio_host": 1.0},
            "llm_trace": [
                {
                    "attempted": False,
                    "source": "keyword_fallback",
                    "reason": "init",
                    "elapsed_ms": 0.0,
                }
            ],
        },
        api_key_override="dummy-key",
    )
    assert out["style_id"] == "radio_host"
    assert out["reason"] == "llm_http_error_fallback"
    assert out["llm_trace"][0]["reason"] == "llm_http_error"


# 函数 `test_llm_step_invalid_tool_name_fallback_numeric`：自动注释模板，需补充详细说明（Google 风格）。
def test_llm_step_invalid_tool_name_fallback_numeric(monkeypatch):
    def _fake_urlopen(*args, **kwargs):
        payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "thought": "用未知工具",
                                "tool": "hack_tool",
                                "args": {"gain_db": 9},
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }
        return _FakeHTTPResponse(json.dumps(payload, ensure_ascii=False))

    monkeypatch.setattr(llm_adapter.urllib.request, "urlopen", _fake_urlopen)

    def _numeric_step(profile, features, target_center_db):
        out = dict(profile)
        out["gain_db"] = float(out.get("gain_db", 0.0)) + 0.5
        return out

    result = llm_adapter.llm_step_agent_profile(
        profile={
            "gain_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -18.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
        features={
            "avg_rms_db": -55.0,
            "peak_db": -20.0,
            "dynamic_span_db": 12.0,
            "bands": {},
        },
        target_center_db=-47.0,
        style_id="natural_chat",
        history=[],
        agent_tools=_TEST_AGENT_TOOLS,
        execute_tool_fn=lambda tool_name, tool_args, profile: dict(profile),
        numeric_step_fn=_numeric_step,
        api_key_override="dummy-key",
    )

    assert result["llm_used"] is False
    assert result["tool_name"] == "numeric"
    assert result["error_code"] == "llm_invalid_tool_name"
    assert result["next_profile"]["gain_db"] == 0.5


# 函数 `test_llm_step_invalid_tool_args_are_sanitized`：自动注释模板，需补充详细说明（Google 风格）。
def test_llm_step_invalid_tool_args_are_sanitized(monkeypatch):
    captured = {}

    def _fake_urlopen(*args, **kwargs):
        payload = {
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "thought": "调增益",
                                "tool": "adjust_gain",
                                "args": {
                                    "gain_db": 2.0,
                                    "bad_key": 123,
                                },
                            },
                            ensure_ascii=False,
                        )
                    }
                }
            ]
        }
        return _FakeHTTPResponse(json.dumps(payload, ensure_ascii=False))

    def _execute_tool(tool_name, tool_args, profile):
        captured["tool_name"] = tool_name
        captured["tool_args"] = dict(tool_args)
        out = dict(profile)
        if "gain_db" in tool_args:
            out["gain_db"] = float(tool_args["gain_db"])
        return out

    monkeypatch.setattr(llm_adapter.urllib.request, "urlopen", _fake_urlopen)

    result = llm_adapter.llm_step_agent_profile(
        profile={
            "gain_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -18.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
        features={
            "avg_rms_db": -55.0,
            "peak_db": -20.0,
            "dynamic_span_db": 12.0,
            "bands": {},
        },
        target_center_db=-47.0,
        style_id="natural_chat",
        history=[],
        agent_tools=_TEST_AGENT_TOOLS,
        execute_tool_fn=_execute_tool,
        numeric_step_fn=lambda p, f, t: p,
        api_key_override="dummy-key",
    )

    assert result["llm_used"] is True
    assert result["tool_name"] == "adjust_gain"
    assert result.get("error_code") == "llm_invalid_tool_args"
    assert captured["tool_name"] == "adjust_gain"
    assert "gain_db" in captured["tool_args"]
    assert "bad_key" not in captured["tool_args"]


# 函数 `test_llm_ab_judge_audio_pair_success`：自动注释模板，需补充详细说明（Google 风格）。
def test_llm_ab_judge_audio_pair_success(monkeypatch):
    reply = {
        "choices": [
            {
                "message": {
                    "content": json.dumps(
                        {
                            "winner": "after",
                            "confidence": 0.86,
                            "reason": "after 更贴近目标音色",
                            "scores": {"before": 0.41, "after": 0.86},
                        },
                        ensure_ascii=False,
                    )
                }
            }
        ]
    }

    monkeypatch.setattr(
        llm_adapter.urllib.request,
        "urlopen",
        lambda *args, **kwargs: _FakeHTTPResponse(
            json.dumps(reply, ensure_ascii=False)
        ),
    )

    out = llm_adapter.llm_ab_judge_audio_pair(
        prompt="更清晰、更有主持感",
        before_audio_base64="ZmFrZV9iZWZvcmU=",
        after_audio_base64="ZmFrZV9hZnRlcg==",
        mime_type="audio/wav",
        api_key_override="dummy-key",
    )

    assert out["winner"] == "after"
    assert 0.0 <= out["confidence"] <= 1.0
    assert isinstance(out["reason"], str) and out["reason"]
    assert out["scores"]["after"] >= out["scores"]["before"]


# 函数 `test_llm_ab_judge_audio_pair_parse_failed`：自动注释模板，需补充详细说明（Google 风格）。
def test_llm_ab_judge_audio_pair_parse_failed(monkeypatch):
    reply = {"choices": [{"message": {"content": "普通文本，不是JSON"}}]}
    monkeypatch.setattr(
        llm_adapter.urllib.request,
        "urlopen",
        lambda *args, **kwargs: _FakeHTTPResponse(
            json.dumps(reply, ensure_ascii=False)
        ),
    )

    try:
        llm_adapter.llm_ab_judge_audio_pair(
            prompt="更像御姐",
            before_audio_base64="AAA",
            after_audio_base64="BBB",
            api_key_override="dummy-key",
        )
        assert False, "should raise"
    except RuntimeError as e:
        assert "ab_judge_parse_failed" in str(e)
