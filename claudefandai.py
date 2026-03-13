import json
import os
import httpx
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse

app = FastAPI()

# 默认模型（当请求里没有指定模型时使用）
DEFAULT_TARGET_MODEL = os.getenv("TARGET_MODEL", "Kimi-K2.5")

# 默认反代（当模型未命中映射时使用）
DEFAULT_OPENAI_API_BASE = os.getenv(
    "OPENAI_API_BASE_DEFAULT",
    "https://modelservice.jdcloud.com/v1",
)

# OpenAI Key（建议通过环境变量注入）
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "pk-e02f61ad-1c81-4149-98cc-8b4b22eb5f06")

# 模型 -> 反代地址 映射表（可按需扩展）
# 说明：
# - key: 模型名（与请求里 model 字段匹配）
# - value: 对应反代基础地址（不带 /chat/completions）
MODEL_PROXY_MAP = {
    "Kimi-K2.5": os.getenv("OPENAI_API_BASE_KIMI", "https://modelservice.jdcloud.com/v1"),
    "Qwen3.5-397B-A17B": os.getenv("OPENAI_API_BASE_QWEN", "https://modelservice.jdcloud.com/v1"),
    "gpt-4o-mini": os.getenv("OPENAI_API_BASE_GPT4O_MINI", "https://api.openai.com/v1"),
    "gpt-4o": os.getenv("OPENAI_API_BASE_GPT4O", "https://api.openai.com/v1"),
}


def resolve_target_model(claude_data: dict) -> str:
    """
    从 Claude 请求中解析目标模型。
    优先级：
      1) 请求体 model
      2) 环境变量 TARGET_MODEL
      3) DEFAULT_TARGET_MODEL
    """
    req_model = claude_data.get("model")
    if isinstance(req_model, str) and req_model.strip():
        return req_model.strip()
    return DEFAULT_TARGET_MODEL


def resolve_openai_base(target_model: str) -> str:
    """
    根据模型名选择反代地址。
    若未命中映射，回退到 DEFAULT_OPENAI_API_BASE。
    """
    return MODEL_PROXY_MAP.get(target_model, DEFAULT_OPENAI_API_BASE)


def transform_messages_to_openai(claude_data):
    """
    将 Claude 格式的消息数组转换为 OpenAI 格式
    """
    openai_messages = []

    # 1. 处理 System Prompt (Claude 在顶层，OpenAI 在 messages 里)
    if "system" in claude_data:
        openai_messages.append({"role": "system", "content": claude_data["system"]})

    # 2. 遍历消息
    for msg in claude_data.get("messages", []):
        role = msg.get("role")
        content = msg.get("content")

        # Claude 的 content 可能是列表（多模态/复杂文本）
        if isinstance(content, list):
            # 简单处理：提取所有 text 类型
            text_content = ""
            for block in content:
                if block.get("type") == "text":
                    text_content += block.get("text", "")
                elif block.get("type") == "tool_use":
                    # 如果需要支持工具调用，这里需要更复杂的逻辑
                    continue
            content = text_content

        openai_messages.append({"role": role, "content": content})

    return openai_messages


@app.post("/v1/messages")
async def proxy_claude_to_openai(request: Request):
    # 1. 获取 Claude Code 发来的数据
    claude_data = await request.json()

    # 2. 解析目标模型并选择反代地址
    target_model = resolve_target_model(claude_data)
    openai_api_base = resolve_openai_base(target_model)

    # 3. 转换为 OpenAI 格式
    openai_payload = {
        "model": target_model,
        "messages": transform_messages_to_openai(claude_data),
        "temperature": claude_data.get("temperature", 1.0),
        "stream": claude_data.get("stream", False),
        "max_tokens": claude_data.get("max_tokens", 4096),
    }

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    timeout = httpx.Timeout(120.0, connect=30.0)
    client = httpx.AsyncClient(timeout=timeout)

    # 4. 处理流式响应 (Claude Code 默认使用流式)
    if openai_payload["stream"]:

        async def stream_generator():
            try:
                async with client.stream(
                    "POST",
                    f"{openai_api_base}/chat/completions",
                    json=openai_payload,
                    headers=headers,
                ) as r:
                    async for line in r.aiter_lines():
                        if not line or line == "data: [DONE]":
                            continue
                        if line.startswith("data: "):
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
                                yield f"data: {json.dumps(claude_event, ensure_ascii=False)}\n\n"

                    # 发送结束标记
                    yield f"data: {json.dumps({'type': 'message_stop'}, ensure_ascii=False)}\n\n"
            finally:
                await client.aclose()

        return StreamingResponse(stream_generator(), media_type="text/event-stream")

    # 5. 处理非流式
    try:
        resp = await client.post(
            f"{openai_api_base}/chat/completions", json=openai_payload, headers=headers
        )
        await client.aclose()
    except Exception as e:
        await client.aclose()
        return JSONResponse(
            status_code=502,
            content={
                "error": "upstream_request_failed",
                "detail": str(e),
                "model": target_model,
                "proxy_base": openai_api_base,
            },
        )

    # 透传上游结果
    try:
        return JSONResponse(status_code=resp.status_code, content=resp.json())
    except Exception:
        return JSONResponse(
            status_code=resp.status_code,
            content={
                "error": "invalid_upstream_response",
                "text": resp.text,
                "model": target_model,
                "proxy_base": openai_api_base,
            },
        )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8181)
