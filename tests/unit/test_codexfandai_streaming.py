# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_codexfandai_streaming.py
import json

import pytest
from fastapi.testclient import TestClient

codexfandai = pytest.importorskip("audio_agent.extensions.llm_models.codexfandai")


# 类 `FakeResponse`：自动注释模板，需补充详细说明（Google 风格）。
class FakeResponse:
    def __init__(self, *, status_code=200, lines=(), body=b""):
        self.status_code = status_code
        self._lines = list(lines)
        self._body = body
        self.closed = False

    async def aiter_lines(self):
        for line in self._lines:
            if isinstance(line, Exception):
                raise line
            yield line

    async def aread(self):
        return self._body

    def json(self):
        return json.loads(self._body.decode("utf-8")) if self._body else {}

    async def aclose(self):
        self.closed = True


# 类 `FakeAsyncClient`：自动注释模板，需补充详细说明（Google 风格）。
class FakeAsyncClient:
    response_factory = None
    sent_requests: list[tuple[dict, bool]] = []

    def __init__(self, timeout=None):
        self.timeout = timeout
        self.closed = False

    def build_request(self, method, url, json=None, headers=None):
        return {
            "method": method,
            "url": url,
            "json": json,
            "headers": headers,
        }

    async def send(self, request, stream=False):
        type(self).sent_requests.append((request, stream))
        assert type(self).response_factory is not None
        return type(self).response_factory(request, stream)

    async def post(self, url, json=None, headers=None):
        request = self.build_request("POST", url, json=json, headers=headers)
        type(self).sent_requests.append((request, False))
        assert type(self).response_factory is not None
        return type(self).response_factory(request, False)

    async def aclose(self):
        self.closed = True

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        await self.aclose()
        return False


# 函数 `client`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.fixture
def client(monkeypatch):
    FakeAsyncClient.sent_requests = []
    monkeypatch.setattr(codexfandai, "UPSTREAM_KEY", "test-key")
    monkeypatch.setattr(codexfandai.httpx, "AsyncClient", FakeAsyncClient)
    with TestClient(codexfandai.app) as test_client:
        yield test_client


# 函数 `_extract_json_sse_events`：自动注释模板，需补充详细说明（Google 风格）。
def _extract_json_sse_events(body: str) -> list[dict]:
    events = []
    for block in body.split("\n\n"):
        payload_line = None
        for line in block.split("\n"):
            if line.startswith("data: {"):
                payload_line = line
                break
        if payload_line is None:
            continue
        events.append(json.loads(payload_line[6:]))
    return events


# 函数 `test_stream_passthrough_keeps_single_completed_and_done`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_passthrough_keeps_single_completed_and_done(client):
    def response_factory(request, stream):
        assert stream is True
        assert request["json"]["model"] == codexfandai.TARGET_MODEL
        return FakeResponse(
            lines=[
                "data: "
                '{"type":"response.created","response":'
                '{"id":"resp_123","status":"in_progress"}}',
                'data: {"type":"response.output_text.delta","delta":"hello"}',
                "data: "
                '{"type":"response.completed","response":'
                '{"id":"resp_123","status":"completed"}}',
                "data: [DONE]",
            ]
        )

    FakeAsyncClient.response_factory = response_factory

    with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "ignored", "stream": True},
    ) as response:
        body = "".join(response.iter_text())

    events = _extract_json_sse_events(body)
    completed_events = [e for e in events if e.get("type") == "response.completed"]

    assert response.status_code == 200
    assert len(completed_events) == 1
    assert completed_events[0]["id"].startswith("evt_")
    assert completed_events[0]["response"]["id"] == "resp_123"
    assert completed_events[0]["response"]["status"] == "completed"
    assert body.count("data: [DONE]") == 1


# 函数 `test_stream_synthesizes_completed_when_upstream_omits_it`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_synthesizes_completed_when_upstream_omits_it(client):
    def response_factory(request, stream):
        assert stream is True
        return FakeResponse(
            lines=[
                "data: "
                '{"type":"response.created","response":'
                '{"id":"resp_456","status":"in_progress"}}',
                'data: {"type":"response.output_text.delta","delta":"hello"}',
                "data: [DONE]",
            ]
        )

    FakeAsyncClient.response_factory = response_factory

    with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "ignored", "stream": True},
    ) as response:
        body = "".join(response.iter_text())

    events = _extract_json_sse_events(body)
    completed_events = [e for e in events if e.get("type") == "response.completed"]

    assert response.status_code == 200
    assert len(completed_events) == 1
    assert completed_events[0]["id"].startswith("evt_")
    assert completed_events[0]["response"]["id"] == "resp_456"
    assert completed_events[0]["response"]["status"] == "completed"
    assert body.count("data: [DONE]") == 1


# 函数 `test_stream_synthesizes_response_id_when_upstream_never_sent_one`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_synthesizes_response_id_when_upstream_never_sent_one(client):
    def response_factory(request, stream):
        assert stream is True
        return FakeResponse(
            lines=[
                'data: {"type":"response.output_text.delta","delta":"hello"}',
                "data: [DONE]",
            ]
        )

    FakeAsyncClient.response_factory = response_factory

    with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "ignored", "stream": True},
    ) as response:
        body = "".join(response.iter_text())

    events = _extract_json_sse_events(body)
    completed_event = [e for e in events if e.get("type") == "response.completed"][0]

    assert response.status_code == 200
    assert completed_event["id"].startswith("evt_")
    assert completed_event["response"]["id"].startswith("resp_")
    assert completed_event["response"]["model"] == codexfandai.TARGET_MODEL
    assert completed_event["response"]["status"] == "completed"
    assert body.count("data: [DONE]") == 1


# 函数 `test_stream_upstream_http_error_returns_json_status`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_upstream_http_error_returns_json_status(client):
    def response_factory(request, stream):
        assert stream is True
        return FakeResponse(
            status_code=502,
            body=b'{"error":"bad gateway"}',
        )

    FakeAsyncClient.response_factory = response_factory

    response = client.post(
        "/v1/responses",
        json={"model": "ignored", "stream": True},
    )

    assert response.status_code == 502
    assert response.json() == {"error": "bad gateway"}


# 函数 `test_stream_truncated_without_done_synthesizes_completed`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_truncated_without_done_synthesizes_completed(client):
    def response_factory(request, stream):
        assert stream is True
        return FakeResponse(
            lines=[
                "data: "
                '{"type":"response.created","response":'
                '{"id":"resp_cut","status":"in_progress"}}',
                ('data: {"type":"response.output_text.delta",' '"delta":"partial"}'),
            ]
        )

    FakeAsyncClient.response_factory = response_factory

    with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "ignored", "stream": True},
    ) as response:
        body = "".join(response.iter_text())

    events = _extract_json_sse_events(body)

    assert response.status_code == 200
    completed_events = [e for e in events if e.get("type") == "response.completed"]

    assert len(completed_events) == 1
    assert completed_events[0]["response"]["id"] == "resp_cut"
    assert completed_events[0]["response"]["status"] == "completed"
    assert body.count("data: [DONE]") == 1


# 函数 `test_stream_request_timeout_is_not_forwarded_upstream`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_request_timeout_is_not_forwarded_upstream(client):
    def response_factory(request, stream):
        assert stream is True
        assert "timeout" not in request["json"]
        return FakeResponse(
            lines=[
                "data: "
                '{"type":"response.completed","response":'
                '{"id":"resp_ok","status":"completed"}}',
                "data: [DONE]",
            ]
        )

    FakeAsyncClient.response_factory = response_factory

    with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "ignored", "stream": True, "timeout": 5},
    ) as response:
        body = "".join(response.iter_text())

    assert response.status_code == 200
    assert "data: [DONE]" in body


# 函数 `test_stream_delta_only_truncated_synthesizes_created_then_completed`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_delta_only_truncated_synthesizes_created_then_completed(client):
    def response_factory(request, stream):
        assert stream is True
        return FakeResponse(
            lines=[
                'data: {"type":"response.output_text.delta","delta":"partial"}',
            ]
        )

    FakeAsyncClient.response_factory = response_factory

    with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "ignored", "stream": True},
    ) as response:
        body = "".join(response.iter_text())

    events = _extract_json_sse_events(body)
    event_types = [event.get("type") for event in events]

    assert response.status_code == 200
    assert "response.created" in event_types
    assert "response.completed" in event_types
    assert event_types.index("response.created") < event_types.index(
        "response.completed"
    )
    assert body.count("data: [DONE]") == 1


# 函数 `test_stream_empty_truncated_falls_back_to_non_stream_response`：自动注释模板，需补充详细说明（Google 风格）。
def test_stream_empty_truncated_falls_back_to_non_stream_response(client):
    def response_factory(request, stream):
        if stream:
            return FakeResponse(lines=[])
        return FakeResponse(
            body=json.dumps(
                {
                    "id": "resp_fallback",
                    "status": "completed",
                    "output": [
                        {
                            "type": "message",
                            "role": "assistant",
                            "content": [
                                {
                                    "type": "output_text",
                                    "text": "fallback answer",
                                }
                            ],
                        }
                    ],
                }
            ).encode("utf-8")
        )

    FakeAsyncClient.response_factory = response_factory

    with client.stream(
        "POST",
        "/v1/responses",
        json={"model": "ignored", "stream": True},
    ) as response:
        body = "".join(response.iter_text())

    events = _extract_json_sse_events(body)
    completed_event = [
        event for event in events if event.get("type") == "response.completed"
    ][0]

    assert response.status_code == 200
    assert completed_event["response"]["id"] == "resp_fallback"
    assert completed_event["response"]["output"][0]["content"][0]["text"] == (
        "fallback answer"
    )
    assert body.count("data: [DONE]") == 1
