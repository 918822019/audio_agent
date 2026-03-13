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
# 若某模型不支持某格式，可自动降级到该格式默认模型
# 环境变量示例：MODEL_DISABLE_RESPONSES="Kimi-K2.5,Qwen3.5-397B-A17B"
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

    # 兜底：所有模型最终都默认走 GPT 5.3-codex
    if not model:
        model = GLOBAL_DEFAULT_MODEL
    return model


def resolve_api_base(model: str) -> str:
    # 需求：所有模型默认反代到 GPT 5.3-codex base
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


def build_upstream_request(format_name: str, body: Dict[str, Any], model: str) -> Tuple[str, Dict[str, Any], bool]:
    # 统一要求：所有模型默认反代到 GPT 5.3-codex 且优先走 responses
    if model == "GPT 5.3-codex":
        payload = dict(body)
        payload["model"] = model
        payload.setdefault("stream", False)
        return "/responses", payload, bool(payload.get("stream"))

    if format_name == "claude":
        payload = {
            "model": model,
            "messages": claude_messages_to_openai_messages(body),
            "temperature": body.get("temperature", 1.0),
            "stream": body.get("stream", False),
            "max_tokens": body.get("max_tokens", 4096),
        }
        if "top_p" in body:
            payload["top_p"] = body.get("top_p")
        if "stop_sequences" in body and isinstance(body.get("stop_sequences"), list):
            payload["stop"] = body.get("stop_sequences")
        return "/chat/completions", payload, bool(payload["stream"])

    if format_name == "openai_chat":
        payload = dict(body)
        payload["model"] = model
        payload.setdefault("stream", False)
        return "/chat/completions", payload, bool(payload.get("stream"))

    payload = dict(body)
    payload["model"] = model
    payload.setdefault("stream", False)
    return "/responses", payload, bool(payload.get("stream"))


def transform_non_stream_response_for_client(format_name: str, upstream_json: Dict[str, Any]) -> Dict[str, Any]:
    if format_name in {"openai_chat", "openai_responses"}:
        return upstream_json

    content_text = ""
    stop_reason = "end_turn"
    usage = upstream_json.get("usage", {})

    if "choices" in upstream_json:
        try:
            choice0 = upstream_json.get("choices", [{}])[0]
            content_text = choice0.get("message", {}).get("content", "") or ""
            finish_reason = choice0.get("finish_reason")
            if finish_reason:
                stop_reason = str(finish_reason)
        except Exception:
            content_text = ""

    if not content_text and "output_text" in upstream_json:
        maybe = upstream_json.get("output_text")
        if isinstance(maybe, str):
            content_text = maybe

    return {
        "id": upstream_json.get("id", f"msg_{uuid.uuid4().hex}"),
        "type": "message",
        "role": "assistant",
        "model": upstream_json.get("model"),
        "content": [{"type": "text", "text": content_text}],
        "stop_reason": stop_reason,
        "usage": usage,
        "_raw": upstream_json,
    }


def transform_stream_line_for_client(format_name: str, line: str) -> Optional[str]:
    if not line:
        return None
    if line.strip() == "data: [DONE]":
        return None
    if not line.startswith("data: "):
        return None

    if format_name in {"openai_chat", "openai_responses"}:
        return f"{line}\n\n"

    try:
        payload = json.loads(line[6:])
    except Exception:
        return None

    delta_text = ""
    if "choices" in payload:
        delta_text = payload.get("choices", [{}])[0].get("delta", {}).get("content", "") or ""
    elif payload.get("type") == "response.output_text.delta":
        delta_text = payload.get("delta", "") or ""

    if delta_text:
        claude_event = {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": delta_text},
        }
        return f"data: {json.dumps(claude_event, ensure_ascii=False)}\n\n"

    return None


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
        transformed = transform_non_stream_response_for_client(format_name, upstream_result)
        if ENABLE_DEBUG_PROXY_META:
            transformed.setdefault("_proxy", {})
            transformed["_proxy"].update(proxy_info)
        return JSONResponse(status_code=status_code, content=transformed, headers={"x-request-id": request_id})

    content = {
        "error": "invalid_upstream_response",
        "text": str(upstream_result),
    }
    if ENABLE_DEBUG_PROXY_META:
        content["_proxy"] = proxy_info
    return JSONResponse(status_code=status_code, content=content, headers={"x-request-id": request_id})


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8181)
