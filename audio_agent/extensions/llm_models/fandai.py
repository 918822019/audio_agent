# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/llm_models/fandai.py
import os
import time
import uuid
from typing import Any

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

app = FastAPI()

UPSTREAM_BASE = os.getenv("JD_UPSTREAM_BASE", "http://ai-api.jdcloud.com/v1")
UPSTREAM_API_KEY = os.getenv("JD_UPSTREAM_API_KEY", "")


def strip_model_prefix(model: str) -> str:
    """执行 `strip_model_prefix` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        model (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if model.startswith("openai/"):
        return model[len("openai/") :]
    return model


def extract_text_from_response(data: dict[str, Any]) -> str:
    """提取text from response。自动生成注释，请校验并补充。
    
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

    if not parts:
        raise ValueError(
            f"Unable to extract assistant text from upstream response: {data}"
        )

    return "".join(parts)


def map_usage(data: dict[str, Any]) -> dict[str, int]:
    """执行 `map_usage` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        data (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    usage = data.get("usage", {})
    if not isinstance(usage, dict):
        usage = {}

    input_tokens = usage.get("input_tokens", 0) or 0
    output_tokens = usage.get("output_tokens", 0) or 0
    total_tokens = usage.get("total_tokens", input_tokens + output_tokens)

    return {
        "prompt_tokens": input_tokens,
        "completion_tokens": output_tokens,
        "total_tokens": total_tokens,
    }


@app.get("/health")
async def health() -> dict[str, str]:
    """执行 `health` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {"status": "ok"}


@app.post("/v1/chat/completions")
async def chat_completions(request: Request):
    """执行 `chat_completions` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        request (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not UPSTREAM_API_KEY:
        raise HTTPException(
            status_code=500, detail="JD_UPSTREAM_API_KEY is not configured"
        )

    body = await request.json()

    model = strip_model_prefix(body.get("model", ""))
    messages = body.get("messages")
    stream = bool(body.get("stream", False))

    if not model:
        raise HTTPException(status_code=400, detail="model is required")

    if messages is None:
        raise HTTPException(status_code=400, detail="messages is required")

    if stream:
        raise HTTPException(
            status_code=400,
            detail="stream=true is not supported by this proxy yet, please run aider with --no-stream",
        )

    upstream_payload: dict[str, Any] = {
        "model": model,
        "input": messages,
        "stream": False,
    }

    upstream_url = f"{UPSTREAM_BASE.rstrip('/')}/responses"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {UPSTREAM_API_KEY}",
    }

    timeout = body.get("timeout", 600)
    try:
        timeout_value = float(timeout)
    except Exception:
        timeout_value = 600.0

    async with httpx.AsyncClient(timeout=timeout_value) as client:
        try:
            upstream_resp = await client.post(
                upstream_url, headers=headers, json=upstream_payload
            )
        except httpx.HTTPError as e:
            raise HTTPException(
                status_code=502, detail=f"Upstream request failed: {e}"
            ) from e

    if upstream_resp.status_code >= 400:
        try:
            err_json = upstream_resp.json()
        except Exception:
            err_json = {"error": {"message": upstream_resp.text}}
        return JSONResponse(status_code=upstream_resp.status_code, content=err_json)

    try:
        upstream_data = upstream_resp.json()
    except Exception as e:
        raise HTTPException(
            status_code=502, detail=f"Upstream returned invalid JSON: {e}"
        ) from e

    try:
        assistant_text = extract_text_from_response(upstream_data)
    except Exception as e:
        raise HTTPException(status_code=502, detail=str(e)) from e

    response_data = {
        "id": f"chatcmpl-{uuid.uuid4().hex}",
        "object": "chat.completion",
        "created": int(time.time()),
        "model": model,
        "choices": [
            {
                "index": 0,
                "message": {
                    "role": "assistant",
                    "content": assistant_text,
                },
                "finish_reason": "stop",
            }
        ],
        "usage": map_usage(upstream_data),
    }

    return JSONResponse(content=response_data)
