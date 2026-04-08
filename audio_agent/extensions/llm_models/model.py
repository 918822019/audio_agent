# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/llm_models/model.py
import os
import time
import requests
from flask import Flask, request, jsonify
import sys

# ================= 配置区 =================
API_KEY = os.getenv("JD_UPSTREAM_API_KEY", "")
JD_API_URL = os.getenv(
    "JD_UPSTREAM_CHAT_URL",
    "https://modelservice.jdcloud.com/v1/chat/completions",
)
REAL_MODEL = os.getenv("JD_UPSTREAM_MODEL", "Kimi-K2.5")  # 京东云实际模型
LOCAL_PORT = int(os.getenv("JD_PROXY_LOCAL_PORT", "5000"))
LOCAL_BASE_URL = f"http://127.0.0.1:{LOCAL_PORT}/v1"
# =========================================

app = Flask(__name__)


def log(msg):
    """执行 `log` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        msg (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    print(f"[{time.strftime('%H:%M:%S')}] {msg}")
    sys.stdout.flush()


@app.route("/v1/v1/messages", methods=["POST"])
@app.route("/v1/messages", methods=["POST"])
def handle_messages():
    """处理messages。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    req_id = str(int(time.time()))
    try:
        if not API_KEY:
            return (
                jsonify({"error": "JD_UPSTREAM_API_KEY is not configured"}),
                500,
            )

        raw_data = request.get_json(force=True)
        if not raw_data:
            log("❌ 收到空请求")
            return jsonify({"error": "Empty"}), 400

        client_model = raw_data.get("model", "unknown")
        log(f"📥 [{req_id}] 收到请求 | 客户端模型: {client_model}")

        # 1. 提取消息
        messages = []
        system_content = ""

        # 处理 system 字段
        if "system" in raw_data:
            s = raw_data["system"]
            if isinstance(s, str):
                system_content = s
            elif isinstance(s, list):
                for b in s:
                    if b.get("type") == "text":
                        system_content += b.get("text", "")

        # 处理 messages 数组
        for msg in raw_data.get("messages", []):
            role = msg.get("role")
            content = msg.get("content")
            if role == "system":
                continue

            text = ""
            if isinstance(content, str):
                text = content
            elif isinstance(content, list):
                for b in content:
                    if b.get("type") == "text":
                        text += b.get("text", "")

            if text.strip():
                messages.append({"role": role, "content": text})

        if system_content.strip():
            messages.insert(0, {"role": "system", "content": system_content})

        # 2. 构造发给京东云的请求
        payload = {
            "model": REAL_MODEL,
            "messages": messages,
            "temperature": raw_data.get("temperature", 0.7),
            "max_tokens": raw_data.get("max_tokens", 10240),
            "stream": False,
        }

        log(f"🔄 转发给京东云 | 模型: {REAL_MODEL} | 消息数: {len(messages)}")

        # 3. 发送请求
        headers = {
            "Authorization": f"Bearer {API_KEY}",
            "Content-Type": "application/json",
        }

        resp = requests.post(
            JD_API_URL,
            json=payload,
            headers=headers,
            timeout=120,
            verify=False,
        )

        if resp.status_code != 200:
            log(f"❌ 京东云报错 {resp.status_code}: {resp.text[:200]}")
            return (
                jsonify(
                    {
                        "type": "error",
                        "error": {
                            "type": "upstream_error",
                            "message": f"Upstream: {resp.text[:200]}",
                        },
                    }
                ),
                502,
            )

        upstream_json = resp.json()
        log("✅ 收到京东云响应")

        # 4. 转换回 Claude 格式
        choice = upstream_json.get("choices", [{}])[0]
        message = choice.get("message", {})
        content_text = message.get("content", "")
        usage = upstream_json.get("usage", {})

        final_resp = {
            "id": f"msg_{req_id}",
            "type": "message",
            "role": "assistant",
            "content": [{"type": "text", "text": content_text}],
            "model": client_model,  # 【关键】回传客户端请求的模型名，欺骗通过校验
            "stop_reason": "end_turn",
            "usage": {
                "input_tokens": usage.get("prompt_tokens", 0),
                "output_tokens": usage.get("completion_tokens", 0),
            },
        }

        return jsonify(final_resp)

    except Exception as e:
        log(f"💥 崩溃: {str(e)}")
        import traceback

        traceback.print_exc()
        return jsonify({"type": "error", "error": {"message": str(e)}}), 500


@app.route("/v1/v1/models", methods=["POST"])
@app.route("/v1/models", methods=["GET"])
def list_models():
    """执行 `list_models` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    log("📋 收到模型列表查询")
    return jsonify(
        {
            "object": "list",
            "data": [
                {"id": "kimi", "object": "model", "owned_by": "moonshot"},
                {
                    "id": "Claude-Opus-4.6",
                    "object": "model",
                    "owned_by": "anthropic",
                },  # 兼容旧请求
                {
                    "id": "claude-sonnet-4-20250514",
                    "object": "model",
                    "owned_by": "anthropic",
                },
            ],
        }
    )


@app.route("/health", methods=["GET"])
def health():
    """执行 `health` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    log("🚀 启动代理服务器...")
    log(f"📍 地址: {LOCAL_BASE_URL}")
    app.run(host="127.0.0.1", port=LOCAL_PORT, debug=False, threaded=True)
