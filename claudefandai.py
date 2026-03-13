import json
import os
from typing import Any, Dict, Tuple

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()

# ===== 基础配置 =====
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")

DEFAULT_OPENAI_API_BASE = os.getenv(
    "OPENAI_API_BASE_DEFAULT",
    "https://modelservice.jdcloud.com/v1",
)

# ===== 不同请求格式对应默认模型 =====
# 可通过环境变量覆盖
FORMAT_DEFAULT_MODEL_MAP: Dict[str, str] = {
    "claude": os.getenv("MODEL_DEFAULT_CLAUDE", "Kimi-K2.5"),
    "openai_chat": os.getenv("MODEL_DEFAULT_OPENAI_CHAT", "Qwen3.5-397B-A17B"),
    "openai_responses": os.getenv("MODEL_DEFAULT_OPENAI_RESPONSES", "gpt-4o-mini"),
}

# ===== 模型 -> 反代地址映射 =====
MODEL_PROXY_MAP: Dict[str, str] = {
    "Kimi-K2.5": os.getenv("OPENAI_API_BASE_KIMI", "https://modelservice.jdcloud.com/v1"),
    "Qwen3.5-397B-A17B": os.getenv("OPENAI_API_BASE_QWEN", "https://modelservice.jdcloud.com/v1"),
    "gpt-4o-mini": os.getenv("OPENAI_API_BASE_GPT4O_MINI", "https://api.openai.com/v1"),
    "gpt-4o": os.getenv("OPENAI_API_BASE_GPT4O", "https://api.openai.com/v1"),
}

# ===== 可选：按格式限制模型白名单（空表示不限制）=====
FORMAT_MODEL_ALLOWLIST: Dict[str, set[str]] = {
    "claude": set(filter(None, os.getenv("ALLOWLIST_CLAUDE", "").split(","))),
    "openai_chat": set(filter(None, os.getenv("ALLOWLIST_OPENAI_CHAT", "").split(","))),
    "openai_responses": set(filter(None, os.getenv("ALLOWLIST_OPENAI_RESPONSES", "").split(","))),
}


def detect_request_format(path: str) -> str:
    p = (path or "").strip().lower()
    if p.endswith("/v1/messages"):
        return "claude"
    if p.endswith("/v1/chat/completions"):
        return "openai_chat"
    if p.endswith("/v1/responses"):
        return "openai_responses"
    return "openai_chat"


def resolve_model(format_name: str, body: Dict[str, Any]) -> str:
    req_model = body.get("model")
    if isinstance(req_model, str) and req_model.strip():
        model = req_model.strip()
    else:
        model = FORMAT_DEFAULT_MODEL_MAP.get(format_name, "gpt-4o-mini")

    allow = FORMAT_MODEL_ALLOWLIST.get(format_name) or set()
    if allow and model not in allow:
        # 若配置了白名单且未命中，回退该格式默认模型
        model = FORMAT_DEFAULT_MODEL_MAP.get(format_name, model)
    return model


def resolve_api_base(model: str) -> str:
    return MODEL_PROXY_MAP.get(model, DEFAULT_OPENAI_API_BASE)


def claude_messages_to_openai_messages(claude_data: Dict[str, Any]) -> list[Dict[str, Any]]:
    out: list[Dict[str, Any]] = []

    system_content = claude_data.get("system")
    if isinstance(system_content, str) and system_content.strip():
        out.append({"role": "system", "content": system_content})

    for msg in claude_data.get("messages", []):
        role = msg.get("role")
        content = msg.get("content")
        if isinstance(content, list):
            text_content = ""
            for block in content:
                if isinstance(block, dict) and block.get("type") == "text":
                    text_content += str(block.get("text", ""))
            content = text_content
        out.append({"role": role, "content": content})
    return out


def build_upstream_request(format_name: str, body: Dict[str, Any], model: str) -> Tuple[str, Dict[str, Any], bool]:
    # 返回: (upstream_path, payload, stream)
    if format_name == "claude":
        payload = {
            "model": model,
            "messages": claude_messages_to_openai_messages(body),
            "temperature": body.get("temperature", 1.0),
            "stream": body.get("stream", False),
            "max_tokens": body.get("max_tokens", 4096),
        }
        return "/chat/completions", payload, bool(payload["stream"])

    if format_name == "openai_chat":
        payload = dict(body)
        payload["model"] = model
        payload.setdefault("stream", False)
        return "/chat/completions", payload, bool(payload.get("stream"))

    # openai_responses
    payload = dict(body)
    payload["model"] = model
    payload.setdefault("stream", False)
    return "/responses", payload, bool(payload.get("stream"))


def transform_non_stream_response_for_client(format_name: str, upstream_json: Dict[str, Any]) -> Dict[str, Any]:
    # 当前策略：尽量透传
    if format_name in {"openai_chat", "openai_responses"}:
        return upstream_json

    # Claude /v1/messages 非流式：尝试从 chat.completions 转成 Claude 风格
    try:
        content = upstream_json.get("choices", [{}])[0].get("message", {}).get("content", "")
    except Exception:
        content = ""

    return {
        "id": upstream_json.get("id"),
        "type": "message",
        "role": "assistant",
        "model": upstream_json.get("model"),
        "content": [{"type": "text", "text": content}],
        "stop_reason": "end_turn",
        "usage": upstream_json.get("usage", {}),
        "_raw": upstream_json,
    }


def transform_stream_line_for_client(format_name: str, line: str) -> str | None:
    if not line or line == "data: [DONE]":
        return None
    if not line.startswith("data: "):
        return None

    # OpenAI 两种格式直接透传 SSE data 行
    if format_name in {"openai_chat", "openai_responses"}:
        return f"{line}\n\n"

    # Claude: 把 chat.completions 的 delta 转成 Claude content_block_delta
    try:
        data = json.loads(line[6:])
        delta = data.get("choices", [{}])[0].get("delta", {}).get("content", "")
    except Exception:
        delta = ""

    if delta:
        claude_event = {
            "type": "content_block_delta",
            "index": 0,
            "delta": {"type": "text_delta", "text": delta},
        }
        return f"data: {json.dumps(claude_event, ensure_ascii=False)}\n\n"
    return None


def final_stream_tail(format_name: str) -> str:
    if format_name == "claude":
        return f"data: {json.dumps({'type': 'message_stop'}, ensure_ascii=False)}\n\n"
    # OpenAI 透传模式仍补 DONE，兼容多数客户端
    return "data: [DONE]\n\n"


async def call_upstream_stream(
    api_base: str,
    path: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
    format_name: str,
):
    timeout = httpx.Timeout(120.0, connect=30.0)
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

            async for line in resp.aiter_lines():
                out = transform_stream_line_for_client(format_name, line)
                if out:
                    yield out
            yield final_stream_tail(format_name)


async def call_upstream_json(
    api_base: str,
    path: str,
    payload: Dict[str, Any],
    headers: Dict[str, str],
) -> Tuple[int, Dict[str, Any] | str]:
    timeout = httpx.Timeout(120.0, connect=30.0)
    async with httpx.AsyncClient(timeout=timeout) as client:
        resp = await client.post(f"{api_base}{path}", json=payload, headers=headers)
        status_code = resp.status_code
        try:
            return status_code, resp.json()
        except Exception:
            return status_code, resp.text


@app.post("/v1/messages")
@app.post("/v1/chat/completions")
@app.post("/v1/responses")
async def universal_proxy(request: Request):
    try:
        body = await request.json()
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": "invalid_json", "detail": str(e)})

    format_name = detect_request_format(str(request.url.path))
    model = resolve_model(format_name, body)
    api_base = resolve_api_base(model)

    upstream_path, upstream_payload, stream = build_upstream_request(format_name, body, model)

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    # 将最终路由信息写入 payload 的 metadata（不影响大部分上游）
    metadata = upstream_payload.get("metadata")
    if not isinstance(metadata, dict):
        metadata = {}
    metadata.update(
        {
            "proxy_format": format_name,
            "proxy_model": model,
            "proxy_base": api_base,
            "proxy_upstream_path": upstream_path,
        }
    )
    upstream_payload["metadata"] = metadata

    if stream:
        return StreamingResponse(
            call_upstream_stream(api_base, upstream_path, upstream_payload, headers, format_name),
            media_type="text/event-stream",
        )

    status_code, upstream_result = await call_upstream_json(api_base, upstream_path, upstream_payload, headers)
    if isinstance(upstream_result, dict):
        transformed = transform_non_stream_response_for_client(format_name, upstream_result)
        transformed.setdefault("_proxy", {})
        transformed["_proxy"].update(
            {
                "format": format_name,
                "model": model,
                "proxy_base": api_base,
                "upstream_path": upstream_path,
            }
        )
        return JSONResponse(status_code=status_code, content=transformed)

    return JSONResponse(
        status_code=status_code,
        content={
            "error": "invalid_upstream_response",
            "text": str(upstream_result),
            "_proxy": {
                "format": format_name,
                "model": model,
                "proxy_base": api_base,
                "upstream_path": upstream_path,
            },
        },
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8181)
