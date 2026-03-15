import os
import sys
import traceback
import httpx
import json
from fastapi import FastAPI, Request
from fastapi.responses import StreamingResponse, JSONResponse

app = FastAPI(title="JD Cloud Stable Stream Proxy")

TARGET_MODEL = "GPT 5.3-codex"
UPSTREAM_KEY = os.getenv(
    "JD_UPSTREAM_API_KEY", "pk-e02f61ad-1c81-4149-98cc-8b4b22eb5f06"
)
UPSTREAM_BASE = os.getenv("JD_UPSTREAM_BASE", "http://ai-api.jdcloud.com/v1")


@app.get("/health")
async def health():
    return {"status": "ok", "target_model": TARGET_MODEL}


@app.post("/v1/responses")
async def proxy_responses(request: Request):
    if not UPSTREAM_KEY:
        return JSONResponse(
            status_code=500, content={"error": "Server missing JD_UPSTREAM_API_KEY"}
        )

    try:
        body = await request.json()
    except Exception as e:
        return JSONResponse(status_code=400, content={"error": f"Invalid JSON: {e}"})

    original_model = body.get("model")
    body["model"] = TARGET_MODEL
    # 调试日志减少频率，避免刷屏
    # print(f"🔄 [FORCE] Client: '{original_model}' -> Upstream: '{TARGET_MODEL}'")

    upstream_url = f"{UPSTREAM_BASE.rstrip('/')}/responses"
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {UPSTREAM_KEY}",
        "User-Agent": "stable-stream-proxy/1.0",
    }

    try:
        timeout_val = float(body.get("timeout", 600))
    except (ValueError, TypeError):
        timeout_val = 600.0

    is_stream = body.get("stream", False)
    client = httpx.AsyncClient(timeout=timeout_val)

    try:
        resp = await client.post(upstream_url, json=body, headers=headers)

        if resp.status_code >= 400:
            error_content = await resp.aread()
            await client.aclose()
            return JSONResponse(
                status_code=resp.status_code,
                content=error_content if error_content else {"error": "Upstream error"},
            )

        if is_stream:
            # print(f"🌊 [STREAM] Starting stable stream...")

            async def stream_generator():
                try:
                    async for chunk in resp.aiter_bytes():
                        yield chunk

                    # 【关键修复】流结束后，强制补发一个标准的 SSE 结束标记
                    # 很多客户端（如 Cursor/Cline）依赖 data: [DONE] 来判断流是否完整结束
                    # 如果上游没发，我们手动补一个，防止客户端报 "closed before completion"
                    print("💉 [INJECT] Sending fake [DONE] to satisfy client.")
                    yield b"data: [DONE]\n\n"

                except httpx.ReadTimeout:
                    print("⚠️ [STREAM] Upstream read timeout.")
                    # 即使超时也尝试发送结束标记
                    yield b"data: [DONE]\n\n"
                except Exception as e:
                    print(f"💥 [STREAM] Read error: {e}")
                    # 出错时也发送结束标记，让客户端优雅退出而不是报错
                    yield b"data: [DONE]\n\n"
                finally:
                    await client.aclose()
                    # print("✅ [STREAM] Connection closed safely.")

            return StreamingResponse(
                stream_generator(),
                media_type="text/event-stream",
                headers={
                    "Cache-Control": "no-cache",
                    "X-Accel-Buffering": "no",
                    "Connection": "keep-alive",
                },
            )

        else:
            content = await resp.aread()
            await client.aclose()
            try:
                data = resp.json() if content else {}
            except:
                data = {"raw_response": content.decode()}
            return JSONResponse(status_code=resp.status_code, content=data)

    except httpx.ConnectError as e:
        await client.aclose()
        return JSONResponse(
            status_code=502, content={"error": f"Upstream connection failed: {e}"}
        )
    except Exception as e:
        await client.aclose()
        traceback.print_exc()
        return JSONResponse(
            status_code=500, content={"error": f"Internal proxy error: {e}"}
        )


if __name__ == "__main__":
    import uvicorn

    port = int(os.getenv("PROXY_PORT", 8001))
    print(f"🚀 Starting Proxy with [DONE] Injection on port {port}...")
    uvicorn.run(app, host="0.0.0.0", port=port)
