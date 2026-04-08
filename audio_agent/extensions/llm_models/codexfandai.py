# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/llm_models/codexfandai.py
import asyncio
from collections.abc import AsyncIterator
from contextlib import suppress
import os
import time
import traceback
import httpx
import json
import uuid
from typing import Any, cast
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse

app = FastAPI(title="JD Cloud Stable Stream Proxy")

TARGET_MODEL = "GPT 5.3-codex"
UPSTREAM_KEY = os.getenv("JD_UPSTREAM_API_KEY", "")
UPSTREAM_BASE = os.getenv("JD_UPSTREAM_BASE", "http://ai-api.jdcloud.com/v1")
STREAM_CONNECT_TIMEOUT_SECONDS = float(
    os.getenv("PROXY_STREAM_CONNECT_TIMEOUT_SECONDS", "30")
)
STREAM_HEARTBEAT_SECONDS = float(os.getenv("PROXY_STREAM_HEARTBEAT_SECONDS", "15"))


def _parse_timeout_seconds(raw_value: Any) -> float:
    """执行 `_parse_timeout_seconds` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        raw_value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        timeout_seconds = float(raw_value)
        return timeout_seconds if timeout_seconds > 0 else 600.0
    except (ValueError, TypeError):
        return 600.0


def _build_stream_timeout(timeout_seconds: float) -> httpx.Timeout:
    """执行 `_build_stream_timeout` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        timeout_seconds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    connect_timeout = min(timeout_seconds, STREAM_CONNECT_TIMEOUT_SECONDS)
    return httpx.Timeout(timeout=None, connect=connect_timeout)


def _build_request_timeout(timeout_seconds: float) -> httpx.Timeout:
    """执行 `_build_request_timeout` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        timeout_seconds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    connect_timeout = min(timeout_seconds, STREAM_CONNECT_TIMEOUT_SECONDS)
    return httpx.Timeout(timeout_seconds, connect=connect_timeout)


def _extract_text_from_response(data: dict[str, Any]) -> str:
    """执行 `_extract_text_from_response` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        data (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    parts: list[str] = []
    output = data.get("output")
    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue

            content = item.get("content")
            if isinstance(content, list):
                for block in content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "output_text" and isinstance(
                        block.get("text"), str
                    ):
                        parts.append(block["text"])

            if item.get("type") == "output_text" and isinstance(item.get("text"), str):
                parts.append(item["text"])

    if not parts and isinstance(data.get("output_text"), str):
        parts.append(data["output_text"])

    return "".join(parts)


async def _fetch_upstream_fallback_response(
    upstream_url: str,
    body: dict[str, Any],
    headers: dict[str, str],
    timeout_val: float,
) -> dict[str, Any] | None:
    """执行 `_fetch_upstream_fallback_response` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upstream_url (Any): 参数说明。
        body (Any): 参数说明。
        headers (Any): 参数说明。
        timeout_val (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    fallback_body = dict(body)
    fallback_body["stream"] = False

    async with httpx.AsyncClient(
        timeout=_build_request_timeout(timeout_val)
    ) as fallback_client:
        fallback_response = await fallback_client.post(
            upstream_url,
            json=fallback_body,
            headers=headers,
        )
        if fallback_response.status_code >= 400:
            return None

        content = await fallback_response.aread()
        if not content:
            return {}
        try:
            payload = json.loads(content)
        except json.JSONDecodeError:
            return None
        return payload if isinstance(payload, dict) else None


def _decode_upstream_json(content: bytes) -> dict[str, Any]:
    """执行 `_decode_upstream_json` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        content (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not content:
        return {}
    try:
        return json.loads(content)
    except (json.JSONDecodeError, TypeError):
        return {
            "error": "Upstream error",
            "detail": content.decode("utf-8", errors="replace"),
        }


def _make_sse_data(payload: Any) -> bytes:
    """执行 `_make_sse_data` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        payload (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(payload, str):
        payload_text = payload
    else:
        payload_text = json.dumps(payload, ensure_ascii=False)
    return f"data: {payload_text}\n\n".encode("utf-8")


def _make_sse_event(payload: dict[str, Any]) -> bytes:
    """执行 `_make_sse_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        payload (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    payload_text = json.dumps(payload, ensure_ascii=False)
    event_type = payload.get("type")
    if isinstance(event_type, str) and event_type.strip():
        return (f"event: {event_type}\n" f"data: {payload_text}\n\n").encode("utf-8")
    return _make_sse_data(payload)


def _extract_response_snapshot(event: dict[str, Any]) -> dict[str, Any] | None:
    """执行 `_extract_response_snapshot` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        event (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    response_obj = event.get("response")
    if isinstance(response_obj, dict):
        typed_response_obj = cast(dict[object, Any], response_obj)
        return {str(key): value for key, value in typed_response_obj.items()}
    return None


def _build_synthetic_completed_event(
    response_snapshot: dict[str, Any],
    output_text: str = "",
) -> dict[str, Any]:
    """执行 `_build_synthetic_completed_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        response_snapshot (Any): 参数说明。
        output_text (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return _normalize_completed_event(
        {
            "type": "response.completed",
            "response": dict(response_snapshot),
        },
        response_snapshot,
        output_text,
    )


def _build_synthetic_created_event(
    response_snapshot: dict[str, Any],
) -> dict[str, Any]:
    """执行 `_build_synthetic_created_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        response_snapshot (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    merged_response = dict(response_snapshot)
    response_id = merged_response.get("id")
    if not isinstance(response_id, str) or not response_id.strip():
        response_id = f"resp_{uuid.uuid4().hex}"
    merged_response["id"] = response_id
    merged_response.setdefault("object", "response")
    merged_response.setdefault("created_at", int(time.time()))
    merged_response.setdefault("model", TARGET_MODEL)
    merged_response.setdefault("status", "in_progress")
    merged_response.setdefault("output", [])

    return {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": "response.created",
        "response": merged_response,
    }


def _build_synthetic_in_progress_event(
    response_snapshot: dict[str, Any],
) -> dict[str, Any]:
    """执行 `_build_synthetic_in_progress_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        response_snapshot (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    merged_response = dict(response_snapshot)
    response_id = merged_response.get("id")
    if not isinstance(response_id, str) or not response_id.strip():
        response_id = f"resp_{uuid.uuid4().hex}"
    merged_response["id"] = response_id
    merged_response.setdefault("object", "response")
    merged_response.setdefault("created_at", int(time.time()))
    merged_response.setdefault("model", TARGET_MODEL)
    merged_response["status"] = "in_progress"
    merged_response.setdefault("output", [])

    return {
        "id": f"evt_{uuid.uuid4().hex}",
        "type": "response.in_progress",
        "response": merged_response,
    }


def _build_minimal_output_from_text(output_text: str) -> list[dict[str, Any]]:
    """执行 `_build_minimal_output_from_text` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        output_text (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    text = output_text.strip()
    if not text:
        return []
    return [
        {
            "id": f"msg_{uuid.uuid4().hex}",
            "type": "message",
            "status": "completed",
            "role": "assistant",
            "content": [
                {
                    "type": "output_text",
                    "text": text,
                    "annotations": [],
                }
            ],
        }
    ]


def _normalize_completed_event(
    event: dict[str, Any],
    response_snapshot: dict[str, Any],
    output_text: str = "",
) -> dict[str, Any]:
    """执行 `_normalize_completed_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        event (Any): 参数说明。
        response_snapshot (Any): 参数说明。
        output_text (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    normalized_event = dict(event)
    response_obj = normalized_event.get("response")
    merged_response = dict(response_snapshot)
    if isinstance(response_obj, dict):
        typed_response_obj = cast(dict[object, Any], response_obj)
        merged_response.update(
            {str(key): value for key, value in typed_response_obj.items()}
        )

    response_id = merged_response.get("id")
    if not isinstance(response_id, str) or not response_id.strip():
        response_id = f"resp_{uuid.uuid4().hex}"
    merged_response["id"] = response_id
    merged_response.setdefault("object", "response")
    merged_response.setdefault("created_at", int(time.time()))
    merged_response.setdefault("model", TARGET_MODEL)
    merged_response.setdefault("output", [])
    if not merged_response.get("output"):
        merged_response["output"] = _build_minimal_output_from_text(output_text)
    merged_response["status"] = "completed"

    event_id = normalized_event.get("id")
    if not isinstance(event_id, str) or not event_id.strip():
        event_id = f"evt_{uuid.uuid4().hex}"

    normalized_event["id"] = event_id
    normalized_event["type"] = "response.completed"
    normalized_event["response"] = merged_response
    return normalized_event


async def _open_upstream_stream(
    upstream_url: str,
    body: dict[str, Any],
    headers: dict[str, str],
    timeout_val: float,
) -> tuple[httpx.AsyncClient, httpx.Response]:
    """执行 `_open_upstream_stream` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upstream_url (Any): 参数说明。
        body (Any): 参数说明。
        headers (Any): 参数说明。
        timeout_val (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    client = httpx.AsyncClient(timeout=_build_stream_timeout(timeout_val))
    request = client.build_request(
        "POST",
        upstream_url,
        json=body,
        headers=headers,
    )
    try:
        response = await client.send(request, stream=True)
        return client, response
    except Exception:
        await client.aclose()
        raise


    return await line_iterator.__anext__()
    """执行 `_read_next_sse_line` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        line_iterator (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


async def _iter_sse_lines(
    response: httpx.Response,
) -> AsyncIterator[str | None]:
    """执行 `_iter_sse_lines` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        response (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    line_iterator = response.aiter_lines()
    pending_line: asyncio.Task[str] | None = None

    try:
        while True:
            if pending_line is None:
                pending_line = asyncio.create_task(_read_next_sse_line(line_iterator))

            done, _ = await asyncio.wait(
                {pending_line},
                timeout=STREAM_HEARTBEAT_SECONDS,
            )
            if not done:
                yield None
                continue

            try:
                yield pending_line.result()
            except StopAsyncIteration:
                return
            finally:
                pending_line = None
    finally:
        if pending_line is not None:
            pending_line.cancel()
            with suppress(asyncio.CancelledError, StopAsyncIteration):
                await pending_line


async def _stream_upstream_response(
    response: httpx.Response,
    client: httpx.AsyncClient,
    request_id: str,
    upstream_url: str,
    body: dict[str, Any],
    headers: dict[str, str],
    timeout_val: float,
):
    """执行 `_stream_upstream_response` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        response (Any): 参数说明。
        client (Any): 参数说明。
        request_id (Any): 参数说明。
        upstream_url (Any): 参数说明。
        body (Any): 参数说明。
        headers (Any): 参数说明。
        timeout_val (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    saw_response_completed = False
    saw_response_created = False
    saw_response_in_progress = False
    saw_done = False
    emitted_completed_to_client = False
    emitted_done_to_client = False
    response_snapshot: dict[str, Any] = {}
    output_text_chunks: list[str] = []

    def _emit_synthetic_created() -> bytes:
        """执行 `_emit_synthetic_created` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        nonlocal response_snapshot, saw_response_created
        synthetic_created = _build_synthetic_created_event(response_snapshot)
        payload = _make_sse_event(synthetic_created)
        response_snapshot = dict(synthetic_created["response"])
        saw_response_created = True
        return payload

    def _emit_synthetic_in_progress() -> bytes:
        """执行 `_emit_synthetic_in_progress` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        nonlocal response_snapshot, saw_response_in_progress
        synthetic_in_progress = _build_synthetic_in_progress_event(response_snapshot)
        payload = _make_sse_event(synthetic_in_progress)
        response_snapshot = dict(synthetic_in_progress["response"])
        saw_response_in_progress = True
        return payload

    def _emit_synthetic_completed() -> bytes:
        """执行 `_emit_synthetic_completed` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        nonlocal saw_response_completed, emitted_completed_to_client
        synthetic_completed = _build_synthetic_completed_event(
            response_snapshot,
            "".join(output_text_chunks),
        )
        payload = _make_sse_event(synthetic_completed)
        saw_response_completed = True
        emitted_completed_to_client = True
        return payload

    try:
        async for line in _iter_sse_lines(response):
            if line is None:
                yield b": keep-alive\n\n"
                continue

            if not line or not line.startswith("data: "):
                continue

            if line.strip() == "data: [DONE]":
                saw_done = True
                continue

            payload_text = line[6:].strip()
            if not payload_text:
                continue

            try:
                event = json.loads(payload_text)
            except json.JSONDecodeError:
                continue

            if not isinstance(event, dict):
                continue

            typed_event = cast(dict[str, Any], event)
            event_type = typed_event.get("type")

            snapshot = _extract_response_snapshot(typed_event)
            if snapshot:
                response_snapshot = snapshot

            if isinstance(event_type, str) and event_type.startswith("response."):
                if event_type == "response.created":
                    if not saw_response_created:
                        yield _make_sse_event(typed_event)
                        saw_response_created = True
                    continue

                if event_type == "response.in_progress":
                    if not saw_response_created:
                        yield _emit_synthetic_created()
                    if not saw_response_in_progress:
                        yield _make_sse_event(typed_event)
                        saw_response_in_progress = True
                    continue

                if event_type == "response.output_text.delta":
                    delta_text = typed_event.get("delta")
                    if isinstance(delta_text, str) and delta_text:
                        output_text_chunks.append(delta_text)

                if not saw_response_created:
                    yield _emit_synthetic_created()
                if not saw_response_in_progress and event_type != "response.completed":
                    yield _emit_synthetic_in_progress()

                if event_type == "response.completed":
                    if not saw_response_in_progress:
                        yield _emit_synthetic_in_progress()
                    normalized_event = _normalize_completed_event(
                        typed_event,
                        response_snapshot,
                        "".join(output_text_chunks),
                    )
                    saw_response_completed = True
                    emitted_completed_to_client = True
                    yield _make_sse_event(normalized_event)
                    continue

                yield _make_sse_event(typed_event)
                continue

        if not saw_response_completed:
            if not output_text_chunks:
                fallback_payload = await _fetch_upstream_fallback_response(
                    upstream_url,
                    body,
                    headers,
                    timeout_val,
                )
                if fallback_payload is not None:
                    fallback_response = fallback_payload.get("response")
                    if isinstance(fallback_response, dict):
                        response_snapshot = dict(
                            cast(dict[str, Any], fallback_response)
                        )
                    else:
                        response_snapshot = dict(fallback_payload)

                    fallback_text = _extract_text_from_response(response_snapshot)
                    if fallback_text:
                        output_text_chunks = [fallback_text]
                        if not saw_response_created:
                            yield _emit_synthetic_created()
                        if not saw_response_in_progress:
                            yield _emit_synthetic_in_progress()
                        yield _emit_synthetic_completed()
                        print(
                            f"ℹ️ [STREAM {request_id}] "
                            "Fallback non-stream response replayed."
                        )
                        emitted_done_to_client = True
                        yield _make_sse_data("[DONE]")
                        if not saw_done:
                            print(
                                f"⚠️ [STREAM {request_id}] "
                                "Upstream stream closed before [DONE]."
                            )
                        print(
                            f"ℹ️ [STREAM {request_id}] tail summary: "
                            f"completed={saw_response_completed}, "
                            f"done={saw_done}, "
                            f"emitted_completed={emitted_completed_to_client}, "
                            f"emitted_done={emitted_done_to_client}"
                        )
                        return
            if not saw_response_created:
                yield _emit_synthetic_created()
            if not saw_response_in_progress:
                yield _emit_synthetic_in_progress()
            yield _emit_synthetic_completed()

        emitted_done_to_client = True
        yield _make_sse_data("[DONE]")

        if not saw_done:
            print(f"⚠️ [STREAM {request_id}] Upstream stream closed before [DONE].")
        print(
            f"ℹ️ [STREAM {request_id}] tail summary: "
            f"completed={saw_response_completed}, "
            f"done={saw_done}, "
            f"emitted_completed={emitted_completed_to_client}, "
            f"emitted_done={emitted_done_to_client}"
        )

    except httpx.ReadTimeout:
        if not saw_response_completed:
            if not saw_response_created:
                yield _emit_synthetic_created()
            if not saw_response_in_progress:
                yield _emit_synthetic_in_progress()
            yield _emit_synthetic_completed()

        emitted_done_to_client = True
        yield _make_sse_data("[DONE]")
        print(f"⚠️ [STREAM {request_id}] Upstream read timeout.")
    except Exception as exc:
        if not saw_response_completed:
            if not saw_response_created:
                yield _emit_synthetic_created()
            if not saw_response_in_progress:
                yield _emit_synthetic_in_progress()
            yield _emit_synthetic_completed()

        emitted_done_to_client = True
        yield _make_sse_data("[DONE]")
        print(f"💥 [STREAM {request_id}] Read error: {exc}")
    finally:
        await response.aclose()
        await client.aclose()


@app.get("/health")
async def health():
    """执行 `health` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {"status": "ok", "target_model": TARGET_MODEL}


@app.post("/v1/responses")
async def proxy_responses(request: Request):
    """执行 `proxy_responses` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        request (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    request_id = request.headers.get("x-request-id", "").strip()
    if not request_id:
        request_id = f"req_{uuid.uuid4().hex[:8]}"

    if not UPSTREAM_KEY:
        return JSONResponse(
            status_code=500,
            content={"error": "Server missing JD_UPSTREAM_API_KEY"},
        )

    try:
        body = dict(await request.json())
    except Exception as e:
        return JSONResponse(
            status_code=400,
            content={"error": f"Invalid JSON: {e}"},
        )

    timeout_val = _parse_timeout_seconds(body.pop("timeout", 600))
    body["model"] = TARGET_MODEL

    upstream_url = f"{UPSTREAM_BASE.rstrip('/')}/responses"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {UPSTREAM_KEY}",
        "User-Agent": "stable-stream-proxy/1.0",
    }

    is_stream = body.get("stream", False)

    if is_stream:
        try:
            client, response = await _open_upstream_stream(
                upstream_url=upstream_url,
                body=body,
                headers=headers,
                timeout_val=timeout_val,
            )
        except httpx.ConnectError as e:
            return JSONResponse(
                status_code=502,
                content={"error": f"Upstream connection failed: {e}"},
            )
        except Exception as e:
            traceback.print_exc()
            return JSONResponse(
                status_code=500,
                content={"error": f"Internal proxy error: {e}"},
            )

        if response.status_code >= 400:
            try:
                error_content = await response.aread()
                error_payload = _decode_upstream_json(error_content)
            finally:
                await response.aclose()
                await client.aclose()
            return JSONResponse(
                status_code=response.status_code,
                content=error_payload,
            )

        return StreamingResponse(
            _stream_upstream_response(
                response,
                client,
                request_id,
                upstream_url,
                body,
                headers,
                timeout_val,
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
                "Connection": "keep-alive",
                "x-request-id": request_id,
            },
        )

    async with httpx.AsyncClient(timeout=_build_request_timeout(timeout_val)) as client:
        try:
            resp = await client.post(upstream_url, json=body, headers=headers)
        except httpx.ConnectError as e:
            return JSONResponse(
                status_code=502,
                content={"error": f"Upstream connection failed: {e}"},
            )
        except Exception as e:
            traceback.print_exc()
            return JSONResponse(
                status_code=500,
                content={"error": f"Internal proxy error: {e}"},
            )

        content = await resp.aread()
        if resp.status_code >= 400:
            return JSONResponse(
                status_code=resp.status_code,
                content=_decode_upstream_json(content),
            )

        try:
            data: Any = resp.json() if content else {}
        except Exception:
            data = {"raw_response": content.decode("utf-8", errors="replace")}
        return JSONResponse(status_code=resp.status_code, content=data)


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PROXY_PORT", 8001))
    print(f"🚀 Starting Proxy with completion-safe streaming on port {port}...")
    uvicorn.run(app, host="0.0.0.0", port=port)
