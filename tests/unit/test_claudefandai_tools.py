# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_claudefandai_tools.py
import json
import pytest

claudefandai = pytest.importorskip("audio_agent.extensions.llm_models.claudefandai")
build_upstream_request = claudefandai.build_upstream_request
make_claude_stream_state = claudefandai.make_claude_stream_state
transform_non_stream_response_for_client = (
    claudefandai.transform_non_stream_response_for_client
)
transform_responses_event_to_claude_events = (
    claudefandai.transform_responses_event_to_claude_events
)


# 函数 `test_build_upstream_request_maps_claude_tools_and_history`：自动注释模板，需补充详细说明（Google 风格）。
def test_build_upstream_request_maps_claude_tools_and_history():
    body = {
        "system": "You are a careful assistant.",
        "messages": [
            {
                "role": "user",
                "content": [{"type": "text", "text": "查一下天气"}],
            },
            {
                "role": "assistant",
                "content": [
                    {
                        "type": "tool_use",
                        "id": "toolu_123",
                        "name": "get_weather",
                        "input": {"city": "Beijing"},
                    }
                ],
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "tool_result",
                        "tool_use_id": "toolu_123",
                        "content": [{"type": "text", "text": "晴天"}],
                    }
                ],
            },
        ],
        "tools": [
            {
                "name": "get_weather",
                "description": "Read weather data",
                "input_schema": {
                    "type": "object",
                    "properties": {
                        "city": {"type": "string"},
                    },
                    "required": ["city"],
                },
            }
        ],
        "tool_choice": {"type": "tool", "name": "get_weather"},
        "stream": True,
        "max_tokens": 10240,
    }

    path, payload, stream = build_upstream_request(
        "claude",
        body,
        "GPT 5.3-codex",
    )

    assert path == "/responses"
    assert stream is True
    assert payload["max_output_tokens"] == 512
    assert payload["tool_choice"] == {
        "type": "function",
        "name": "get_weather",
    }
    assert payload["tools"] == [
        {
            "type": "function",
            "name": "get_weather",
            "description": "Read weather data",
            "parameters": {
                "type": "object",
                "properties": {"city": {"type": "string"}},
                "required": ["city"],
            },
        }
    ]
    assert payload["input"] == [
        {
            "role": "system",
            "content": [
                {
                    "type": "input_text",
                    "text": "You are a careful assistant.",
                }
            ],
        },
        {
            "role": "user",
            "content": [{"type": "input_text", "text": "查一下天气"}],
        },
        {
            "type": "function_call",
            "call_id": "toolu_123",
            "name": "get_weather",
            "arguments": '{"city":"Beijing"}',
        },
        {
            "type": "function_call_output",
            "call_id": "toolu_123",
            "output": "晴天",
        },
    ]


# 函数 `test_transform_non_stream_response_for_claude_tool_use`：自动注释模板，需补充详细说明（Google 风格）。
def test_transform_non_stream_response_for_claude_tool_use():
    upstream_json = {
        "id": "resp_123",
        "status": "completed",
        "usage": {
            "input_tokens": 12,
            "output_tokens": 7,
            "total_tokens": 19,
        },
        "output": [
            {
                "type": "message",
                "content": [
                    {"type": "output_text", "text": "我来调用工具。"},
                ],
            },
            {
                "type": "function_call",
                "call_id": "call_123",
                "name": "get_weather",
                "arguments": '{"city":"Beijing"}',
            },
        ],
    }

    response = transform_non_stream_response_for_client(
        "claude",
        upstream_json,
        model="GPT 5.3-codex",
    )

    assert response["id"] == "resp_123"
    assert response["stop_reason"] == "tool_use"
    assert response["content"] == [
        {"type": "text", "text": "我来调用工具。"},
        {
            "type": "tool_use",
            "id": "call_123",
            "name": "get_weather",
            "input": {"city": "Beijing"},
        },
    ]
    assert response["usage"] == {"input_tokens": 12, "output_tokens": 7}


# 函数 `test_transform_responses_event_to_claude_events_for_tool_use_stream`：自动注释模板，需补充详细说明（Google 风格）。
def test_transform_responses_event_to_claude_events_for_tool_use_stream():
    state = make_claude_stream_state()

    added_events = transform_responses_event_to_claude_events(
        {
            "type": "response.output_item.added",
            "output_index": 0,
            "item": {
                "type": "function_call",
                "id": "fc_1",
                "call_id": "call_123",
                "name": "get_weather",
            },
        },
        state,
    )
    assert len(added_events) == 1
    added_payload = json.loads(added_events[0][6:])
    assert added_payload == {
        "type": "content_block_start",
        "index": 0,
        "content_block": {
            "type": "tool_use",
            "id": "call_123",
            "name": "get_weather",
            "input": {},
        },
    }

    delta_events = transform_responses_event_to_claude_events(
        {
            "type": "response.function_call_arguments.delta",
            "output_index": 0,
            "delta": '{"city":"Bei',
        },
        state,
    )
    delta_payload = json.loads(delta_events[0][6:])
    assert delta_payload == {
        "type": "content_block_delta",
        "index": 0,
        "delta": {
            "type": "input_json_delta",
            "partial_json": '{"city":"Bei',
        },
    }

    done_events = transform_responses_event_to_claude_events(
        {
            "type": "response.output_item.done",
            "output_index": 0,
            "item": {
                "type": "function_call",
                "id": "fc_1",
                "call_id": "call_123",
                "name": "get_weather",
                "arguments": '{"city":"Beijing"}',
            },
        },
        state,
    )
    done_payload = json.loads(done_events[0][6:])
    assert done_payload == {
        "type": "content_block_stop",
        "index": 0,
    }

    completed_events = transform_responses_event_to_claude_events(
        {
            "type": "response.completed",
            "response": {
                "usage": {
                    "input_tokens": 12,
                    "output_tokens": 4,
                    "total_tokens": 16,
                }
            },
        },
        state,
    )
    assert len(completed_events) == 2
    message_delta = json.loads(completed_events[0][6:])
    assert message_delta == {
        "type": "message_delta",
        "delta": {"stop_reason": "tool_use"},
        "usage": {"input_tokens": 12, "output_tokens": 4},
    }
    assert completed_events[1] == 'data: {"type": "message_stop"}\n\n'
