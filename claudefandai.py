import json
import os
import time
import uuid
from typing import Any, Dict, Optional, Tuple

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()

# ===== 基础配置 =====
DEFAULT_OPENAI_API_BASE = os.getenv(
    "OPENAI_API_BASE_DEFAULT",
    "http://ai-api.jdcloud.com/v1",
)

DEFAULT_TIMEOUT_SECONDS = float(os.getenv("PROXY_TIMEOUT_SECONDS", "120"))
DEFAULT_CONNECT_TIMEOUT_SECONDS = float(os.getenv("PROXY_CONNECT_TIMEOUT_SECONDS", "30"))
DEFAULT_MAX_RETRIES = int(os.getenv("PROXY_MAX_RETRIES", "2"))
DEFAULT_RETRY_BACKOFF_SECONDS = float(os.getenv("PROXY_RETRY_BACKOFF_SECONDS", "0.8"))
ENABLE_DEBUG_PROXY_META = os.getenv("PROXY_DEBUG_META", "true").lower() in {"1", "true", "yes", "on"}

# ===== 统一默认模型：所有格式默认走 GPT 5.3-codex =====
GLOBAL_DEFAULT_MODEL = os.getenv("MODEL_DEFAULT_ALL", "GPT 5.3-codex")

# ===== 不同请求格式对应默认模型（统一指向 GLOBAL_DEFAULT_MODEL）=====
FORMAT_DEFAULT_MODEL_MAP: Dict[str, str] = {
    "claude": os.getenv("MODEL_DEFAULT_CLAUDE", GLOBAL_DEFAULT_MODEL),
    "openai_chat": os.getenv("MODEL_DEFAULT_OPENAI_CHAT", GLOBAL_DEFAULT_MODEL),
    "openai_responses": os.getenv("MODEL_DEFAULT_OPENAI_RESPONSES", GLOBAL_DEFAULT_MODEL),
}

# ===== 模型别名规范化 =====
MODEL_ALIASES: Dict[str, str] = {
    "gpt 5.3-codex": "GPT 5.3-codex",
    "gpt-5.3-codex": "GPT 5.3-codex",
    "gpt5.3-codex": "GPT 5.3-codex",
    "gpt codex3": "GPT 5.3-codex",
    "gpt-codex3": "GPT 5.3-codex",
    "codex3": "GPT 5.3-codex",
    "gpt 5.3 codex": "GPT 5.3-codex",
}

# ===== 模型 -> 反代地址映射 =====
# 需求：所有模型默认反代到 GPT 5.3-codex 的 base
GPT53_CODEX_BASE = os.getenv("OPENAI_API_BASE_GPT_CODEX3", "http://ai-api.jdcloud.com/v1")

MODEL_PROXY_MAP: Dict[str, str] = {
    "GPT 5.3-codex": GPT53_CODEX_BASE,
}

# ===== 模型 -> API Key 映射（可选）=====
# 优先级：模型专属 key > 请求头 Bearer > OPENAI_API_KEY
MODEL_API_KEY_MAP: Dict[str, str] = {
    "GPT 5.3-codex": os.getenv("OPENAI_API_KEY_GPT_CODEX3", ""),
}

GLOBAL_OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

# ===== 可选：按格式限制模型白名单（空表示不限制）=====
FORMAT_MODEL_ALLOWLIST: Dict[str, set[str]] = {
    "claude": set(filter(None, [x.strip() for x in os.getenv("ALLOWLIST_CLAUDE", "").split(",")])),
    "openai_chat": set(filter(None, [x.strip() for x in os.getenv("ALLOWLIST_OPENAI_CHAT", "").split(",")])),
    "openai_responses": set(filter(None, [x.strip() for x in os.getenv("ALLOWLIST_OPENAI_RESPONSES", "").split(",")])),
}

# ===== 格式能力矩阵（可选）=====
MODEL_DISABLE_RESPONSES = set(filter(None, [x.strip() for x in os.getenv("MODEL_DISABLE_RESPONSES", "").split(",")]))
MODEL_DISABLE_CLAUDE = set(filter(None, [x.strip() for x in os.getenv("MODEL_DISABLE_CLAUDE", "").split(",")]))


def now_ms() -> int:
    return int(time.time() * 1000)


def detect_request_format(path: str) -> str:
    p = (path or "").strip().lower()
    if p.endswith("/v1/messages"):
        return "claude"
    if p.endswith("/v1/chat/completions"):
        return "openai_chat"
    if p.endswith("/v1/responses"):
        return "openai_responses"
    return "openai_chat"


def get_bearer_from_request(request: Request) -> str:
    auth = request.headers.get("authorization", "")
    if isinstance(auth, str) and auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def normalize_model_name(model: str) -> str:
    if not isinstance(model, str):
        return GLOBAL_DEFAULT_MODEL
    m = model.strip()
    if not m:
        return GLOBAL_DEFAULT_MODEL
    return MODEL_ALIASES.get(m.lower(), m)


def resolve_model(format_name: str, body: Dict[str, Any]) -> str:
    req_model = body.get("model")
    if isinstance(req_model, str) and req_model.strip():
        model = normalize_model_name(req_model.strip())
    else:
        model = normalize_model_name(FORMAT_DEFAULT_MODEL_MAP.get(format_name, GLOBAL_DEFAULT_MODEL))

    allow = FORMAT_MODEL_ALLOWLIST.get(format_name) or set()
    if allow and model not in allow:
        model = normalize_model_name(FORMAT_DEFAULT_MODEL_MAP.get(format_name, GLOBAL_DEFAULT_MODEL))

    if format_name == "openai_responses" and model in MODEL_DISABLE_RESPONSES:
        model = normalize_model_name(FORMAT_DEFAULT_MODEL_MAP.get("openai_responses", GLOBAL_DEFAULT_MODEL))
    if format_name == "claude" and model in MODEL_DISABLE_CLAUDE:
        model = normalize_model_name(FORMAT_DEFAULT_MODEL_MAP.get("claude", GLOBAL_DEFAULT_MODEL))

    if not model:
        model = GLOBAL_DEFAULT_MODEL
    return model


def resolve_api_base(model: str) -> str:
    return MODEL_PROXY_MAP.get(model, GPT53_CODEX_BASE)


def resolve_api_key(model: str, request_bearer: str) -> str:
    model_key = MODEL_API_KEY_MAP.get(model, "").strip()
    if model_key:
        return model_key
    if request_bearer:
        return request_bearer
    return GLOBAL_OPENAI_API_KEY


def claude_messages_to_openai_messages(claude_data: Dict[str, Any]) -> list[Dict[str, Any]]:
    out: list[Dict[str, Any]] = []

    system_content = claude_data.get("system")
    if isinstance(system_content, str) and system_content.strip():
        out.append({"role": "system", "content": system_content})

    for msg in claude_data.get("messages", []):
        if not isinstance(msg, dict):
            continue
        role = msg.get("role")
        content = msg.get("content")
        if isinstance(content, list):
            text_parts: list[str] = []
            for block in content:
                if isinstance(block, dict):
                    if block.get("type") == "text":
                        text_parts.append(str(block.get("text", "")))
            content = "".join(text_parts)
        out.append({"role": role, "content": content})
    return out


def openai_messages_to_responses_input(messages: list[Dict[str, Any]]) -> list[Dict[str, Any]]:
    items: list[Dict[str, Any]] = []
    for msg in messages:
        if not isinstance(msg, dict):
            continue
        role = str(msg.get("role", "user"))
        content = msg.get("content", "")
        if isinstance(content, str):
            items.append(
                {
                    "role": role,
                    "content": [
                        {
                            "type": "input_text",
                            "text": content,
                        }
                    ],
                }
            )
        elif isinstance(content, list):
            text_joined = []
            for part in content:
                if isinstance(part, dict):
                    if part.get("type") in {"text", "input_text"}:
                        text_joined.append(str(part.get("text", "")))
                    elif "text" in part:
                        text_joined.append(str(part.get("text", "")))
                elif isinstance(part, str):
                    text_joined.append(part)
            items.append(
                {
                    "role": role,
                    "content": [
                        {
                            "type": "input_text",
                            "text": "".join(text_joined),
                        }
                    ],
                }
            )
        else:
            items.append(
                {
                    "role": role,
                    "content": [
                        {
                            "type": "input_text",
                            "text": str(content),
                        }
                    ],
                }
            )
    return items


def extract_text_from_responses_json(obj: Dict[str, Any]) -> str:
    if not isinstance(obj, dict):
        return ""
    out_text = obj.get("output_text")
    if isinstance(out_text, str) and out_text:
        return out_text

    output = obj.get("output")
    if isinstance(output, list):
        chunks: list[str] = []
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            if isinstance(content, list):
                for c in content:
                    if isinstance(c, dict):
                        t = c.get("text")
                        if isinstance(t, str) and t:
                            chunks.append(t)
        if chunks:
            return "".join(chunks)
    return ""


def build_upstream_request(format_name: str, body: Dict[str, Any], model: str) -> Tuple[str, Dict[str, Any], bool]:
    # 强制统一转为 Responses API 上游请求
    stream = bool(body.get("stream", False))
    payload: Dict[str, Any] = {
        "model": model,
        "stream": stream,
    }

    if format_name == "openai_responses":
        payload.update(dict(body))
        payload["model"] = model
        payload["stream"] = stream
        payload.setdefault("input", body.get("input", ""))
        return "/responses", payload, stream

    if format_name == "openai_chat":
        messages = body.get("messages", [])
        if not isinstance(messages, list):
            messages = []
        payload["input"] = openai_messages_to_responses_input(messages)
        if "temperature" in body:
            payload["temperature"] = body.get("temperature")
        if "max_tokens" in body:
            payload["max_output_tokens"] = body.get("max_tokens")
        if "top_p" in body:
            payload["top_p"] = body.get("top_p")
        return "/responses", payload, stream

    # claude
    messages = claude_messages_to_openai_messages(body)
    payload["input"] = openai_messages_to_responses_input(messages)
    if "temperature" in body:
        payload["temperature"] = body.get("temperature")
    if "max_tokens" in body:
        payload["max_output_tokens"] = body.get("max_tokens")
    if "top_p" in body:
        payload["top_p"] = body.get("top_p")
    return "/responses", payload, stream


def transform_non_stream_response_for_client(format_name: str, upstream_json: Dict[str, Any], model: str) -> Dict[str, Any]:
    if format_name == "openai_responses":
        return upstream_json

    text = extract_text_from_responses_json(upstream_json)

    if format_name == "openai_chat":
        return {
            "id": upstream_json.get("id", f"chatcmpl_{uuid.uuid4().hex}"),
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": text},
                    "finish_reason": "stop",
                }
            ],
            "usage": upstream_json.get("usage", {}),
            "_raw": upstream_json,
        }

    # claude
    return {
        "id": upstream_json.get("id", f"msg_{uuid.uuid4().hex}"),
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": [{"type": "text", "text": text}],
        "stop_reason": "end_turn",
        "usage": upstream_json.get("usage", {}),
        "_raw": upstream_json,
    }


def transform_stream_line_for_client(format_name: str, line: str) -> Optional[str]:
    if not line:
        return None
    if line.strip() == "data: [DONE]":
        return None
    if not line.startswith("data: "):
        return None

    try:
        payload = json.loads(line[6:])
    except Exception:
        return None

    delta_text = ""
    if payload.get("type") in {"response.output_text.delta", "response.completed"}:
        if payload.get("type") == "response.output_text.delta":
            delta_text = str(payload.get("delta", "") or "")
        elif payload.get("type") == "response.completed":
            response_obj = payload.get("response", {})
            if isinstance(response_obj, dict):
                delta_text = extract_text_from_responses_json(response_obj)

    if format_name == "openai_responses":
        return f"{line}\n\n"

    if format_name == "openai_chat":
        if not delta_text:
            return None
        chat_delta = {
            "id": f"chatcmpl_chunk_{uuid.uuid4().hex}",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": delta_text},
                    "finish_reason": None,
                }
            ],
        }
        return f"data: {json.dumps(chat_delta, ensure_ascii=False)}\n\n"

    # claude
    if not delta_text:
        return None
    claude_event = {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "text_delta", "text": delta_text},
    }
    return f"data: {json.dumps(claude_event, ensure_ascii=False)}\n\n"


def final_stream_tail(format_name: str) -> str:
    if format_name == "claude":
        return f"data: {json.dumps({'type': 'message_stop'}, ensure_ascii=False)}\n\n"
    return "data: [DONE]\n\n"


def build_proxy_meta(
    request_id: str,
    format_name: str,
    model: str,
    api_base: str,
    upstream_path: str,
    started_ms: int,
) -> Dict[str, Any]:
    return {
        "request_id": request_id,
        "format": format_name,
        "model": model,
        "proxy_base": api_base,
        "upstream_path": upstream_path,
        "started_ms": started_ms,
        "elapsed_ms": max(0, now_ms() - started_ms),
    }


async def post_with_retry(
    client: httpx.AsyncClient,
    url: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    max_retries: int,
    backoff_seconds: float,
):
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            return await client.post(url, json=payload, headers=headers)
        except Exception as exc:
            last_exc = exc
            if attempt >= max_retries:
                raise
            await asyncio_sleep(backoff_seconds * (2 ** attempt))
    if last_exc:
        raise last_exc
    raise RuntimeError("unknown_retry_error")


async def asyncio_sleep(seconds: float) -> None:
    import asyncio
    await asyncio.sleep(max(0.0, seconds))


async def call_upstream_stream(
    api_base: str,
    path: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    format_name: str,
    max_retries: int,
    backoff_seconds: float,
):
    timeout = httpx.Timeout(DEFAULT_TIMEOUT_SECONDS, connect=DEFAULT_CONNECT_TIMEOUT_SECONDS)
    last_error = None
    for attempt in range(max_retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", f"{api_base}{path}", json=payload, headers=headers) as resp:
                    if resp.status_code >= 400:
                        body_text = await resp.aread()
                        err = {
                            "error": "upstream_stream_failed",
                            "status_code": resp.status_code,
                            "detail": body_text.decode("utf-8", errors="replace"),
                        }
                        yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"
                        return

                    if format_name == "claude":
                        start_evt = {"type": "message_start", "message": {"id": f"msg_{uuid.uuid4().hex}", "type": "message", "role": "assistant", "content": []}}
                        yield f"data: {json.dumps(start_evt, ensure_ascii=False)}\n\n"
                        cb_start_evt = {"type": "content_block_start", "index": 0, "content_block": {"type": "text", "text": ""}}
                        yield f"data: {json.dumps(cb_start_evt, ensure_ascii=False)}\n\n"

                    async for line in resp.aiter_lines():
                        out = transform_stream_line_for_client(format_name, line)
                        if out:
                            yield out

                    if format_name == "claude":
                        cb_stop_evt = {"type": "content_block_stop", "index": 0}
                        yield f"data: {json.dumps(cb_stop_evt, ensure_ascii=False)}\n\n"
                    yield final_stream_tail(format_name)
                    return
        except Exception as exc:
            last_error = exc
            if attempt >= max_retries:
                break
            await asyncio_sleep(backoff_seconds * (2 ** attempt))

    err = {
        "error": "upstream_stream_exception",
        "detail": str(last_error) if last_error else "unknown",
    }
    yield f"data: {json.dumps(err, ensure_ascii=False)}\n\n"


async def call_upstream_json(
    api_base: str,
    path: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    max_retries: int,
    backoff_seconds: float,
) -> Tuple[int, Dict[str, Any] | str]:
    timeout = httpx.Timeout(DEFAULT_TIMEOUT_SECONDS, connect=DEFAULT_CONNECT_TIMEOUT_SECONDS)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await post_with_retry(
            client=client,
            url=f"{api_base}{path}",
            payload=payload,
            headers=headers,
            max_retries=max_retries,
            backoff_seconds=backoff_seconds,
        )
        status_code = resp.status_code
        try:
            return status_code, resp.json()
        except Exception:
            return status_code, resp.text


@app.get("/healthz")
async def healthz():
    return {"ok": True, "service": "claudefandai", "ts": now_ms()}


@app.get("/proxy/meta")
async def proxy_meta():
    return {
        "ok": True,
        "default_api_base": DEFAULT_OPENAI_API_BASE,
        "global_default_model": GLOBAL_DEFAULT_MODEL,
        "format_default_model_map": FORMAT_DEFAULT_MODEL_MAP,
        "model_aliases": MODEL_ALIASES,
        "model_proxy_map": MODEL_PROXY_MAP,
        "fallback_proxy_base": GPT53_CODEX_BASE,
        "forced_upstream_api": "/responses",
        "allowlist": {k: sorted(list(v)) for k, v in FORMAT_MODEL_ALLOWLIST.items()},
        "disable_matrix": {
            "responses": sorted(list(MODEL_DISABLE_RESPONSES)),
            "claude": sorted(list(MODEL_DISABLE_CLAUDE)),
        },
        "timeouts": {
            "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
            "connect_timeout_seconds": DEFAULT_CONNECT_TIMEOUT_SECONDS,
        },
        "retries": {
            "max_retries": DEFAULT_MAX_RETRIES,
            "retry_backoff_seconds": DEFAULT_RETRY_BACKOFF_SECONDS,
        },
    }


@app.post("/v1/messages")
@app.post("/v1/chat/completions")
@app.post("/v1/responses")
async def universal_proxy(request: Request):
    started_ms = now_ms()
    request_id = request.headers.get("x-request-id", "").strip() or uuid.uuid4().hex

    try:
        body = await request.json()
    except Exception as e:
        return JSONResponse(
            status_code=400,
            content={"error": "invalid_json", "detail": str(e), "request_id": request_id},
        )

    format_name = detect_request_format(str(request.url.path))
    model = resolve_model(format_name, body)
    api_base = resolve_api_base(model)

    upstream_path, upstream_payload, stream = build_upstream_request(format_name, body, model)

    bearer_from_req = get_bearer_from_request(request)
    api_key = resolve_api_key(model, bearer_from_req)
    if not api_key:
        return JSONResponse(
            status_code=401,
            content={
                "error": "missing_api_key",
                "detail": "未找到可用 API Key（模型专属、请求头、OPENAI_API_KEY 均为空）",
                "request_id": request_id,
                "_proxy": build_proxy_meta(request_id, format_name, model, api_base, upstream_path, started_ms),
            },
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "x-request-id": request_id,
    }

    metadata = upstream_payload.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    metadata.update(
        {
            "proxy_format": format_name,
            "proxy_model": model,
            "proxy_base": api_base,
            "proxy_upstream_path": upstream_path,
            "proxy_request_id": request_id,
            "proxy_global_default_model": GLOBAL_DEFAULT_MODEL,
            "proxy_forced_responses": True,
        }
    )
    upstream_payload["metadata"] = metadata

    if stream:
        return StreamingResponse(
            call_upstream_stream(
                api_base=api_base,
                path=upstream_path,
                payload=upstream_payload,
                headers=headers,
                format_name=format_name,
                max_retries=DEFAULT_MAX_RETRIES,
                backoff_seconds=DEFAULT_RETRY_BACKOFF_SECONDS,
            ),
            media_type="text/event-stream",
            headers={"x-request-id": request_id},
        )

    try:
        status_code, upstream_result = await call_upstream_json(
            api_base=api_base,
            path=upstream_path,
            payload=upstream_payload,
            headers=headers,
            max_retries=DEFAULT_MAX_RETRIES,
            backoff_seconds=DEFAULT_RETRY_BACKOFF_SECONDS,
        )
    except Exception as e:
        return JSONResponse(
            status_code=502,
            content={
                "error": "upstream_request_failed",
                "detail": str(e),
                "_proxy": build_proxy_meta(request_id, format_name, model, api_base, upstream_path, started_ms),
            },
            headers={"x-request-id": request_id},
        )

    proxy_info = build_proxy_meta(request_id, format_name, model, api_base, upstream_path, started_ms)

    if isinstance(upstream_result, dict):
        transformed = transform_non_stream_response_for_client(format_name, upstream_result, model=model)
        if ENABLE_DEBUG_PROXY_META:
            transformed.setdefault("_proxy", {})
            transformed["_proxy"].update(proxy_info)
            transformed["_proxy"]["forced_responses"] = True
        return JSONResponse(status_code=status_code, content=transformed, headers={"x-request-id": request_id})

    content = {
        "error": "invalid_upstream_response",
        "text": str(upstream_result),
    }
    if ENABLE_DEBUG_PROXY_META:
        content["_proxy"] = proxy_info
        content["_proxy"]["forced_responses"] = True
    return JSONResponse(status_code=status_code, content=content, headers={"x-request-id": request_id})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8181)
