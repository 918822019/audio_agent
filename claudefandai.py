import json
import httpx
from fastapi import FastAPI, Request, Response
from fastapi.responses import StreamingResponse

app = FastAPI()

# 目标 OpenAI 接口地址
OPENAI_API_BASE = (
    "https://modelservice.jdcloud.com/v1"  # 也可以是 localhost:11434 (Ollama)
)
OPENAI_API_KEY = "pk-e02f61ad-1c81-4149-98cc-8b4b22eb5f06"
TARGET_MODEL = "Kimi-K2.5"  # 强制转换后的模型名称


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

    # 2. 转换为 OpenAI 格式
    openai_payload = {
        "model": TARGET_MODEL,
        "messages": transform_messages_to_openai(claude_data),
        "temperature": claude_data.get("temperature", 1.0),
        "stream": claude_data.get("stream", False),
        "max_tokens": claude_data.get("max_tokens", 4096),
    }

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY}",
        "Content-Type": "application/json",
    }

    client = httpx.AsyncClient()

    # 3. 处理流式响应 (Claude Code 默认使用流式)
    if openai_payload["stream"]:

        async def stream_generator():
            async with client.stream(
                "POST",
                f"{OPENAI_API_BASE}/chat/completions",
                json=openai_payload,
                headers=headers,
            ) as r:
                async for line in r.aiter_lines():
                    if not line or line == "data: [DONE]":
                        continue
                    if line.startswith("data: "):
                        # 解析 OpenAI 的 chunk 并伪装成 Claude 的事件格式
                        data = json.loads(line[6:])
                        delta = data["choices"][0].get("delta", {}).get("content", "")
                        if delta:
                            claude_event = {
                                "type": "content_block_delta",
                                "index": 0,
                                "delta": {"type": "text_delta", "text": delta},
                            }
                            yield f"data: {json.dumps(claude_event)}\n\n"

                # 发送结束标记
                yield f"data: {json.dumps({'type': 'message_stop'})}\n\n"

        return StreamingResponse(stream_generator(), media_type="text/event-stream")

    # 4. 处理非流式 (略)
    else:
        resp = await client.post(
            f"{OPENAI_API_BASE}/chat/completions", json=openai_payload, headers=headers
        )
        return resp.json()


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8181)
