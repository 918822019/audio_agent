# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/llm_models/test_api.py
import requests
import os

# 配置你的参数
API_KEY = os.getenv("JD_UPSTREAM_API_KEY", "")
BASE_URL = os.getenv("JD_TEST_API_URL", "https://modelservice.jdcloud.com/v1/messages")
MODEL = os.getenv("JD_TEST_API_MODEL", "GPT-5.3-codex")


def run_request_case(description, headers, data):
    """运行request case。自动生成注释，请校验并补充。
    
    Args:
        description (Any): 参数说明。
        headers (Any): 参数说明。
        data (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    print(f"\n--- 测试方案: {description} ---")
    try:
        # 禁用 SSL 检查（模拟 NODE_TLS_REJECT_UNAUTHORIZED=0）
        response = requests.post(
            BASE_URL,
            headers=headers,
            json=data,
            verify=False,
        )
        print(f"状态码: {response.status_code}")
        print(f"返回结果: {response.text}")
    except Exception as e:
        print(f"请求失败: {e}")


def main():
    """执行 `main` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    if not API_KEY:
        print("请先设置环境变量 JD_UPSTREAM_API_KEY")
        return

    # --- 方案 A: 模拟 Claude Code 默认请求 (最可能失败) ---
    headers_a = {
        "x-api-key": API_KEY,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
    }
    data_a = {
        "model": MODEL,
        "max_tokens": 10240,
        "messages": [{"role": "user", "content": "你好"}],
    }
    run_request_case("Claude 原生格式 (带 anthropic-version)", headers_a, data_a)

    # --- 方案 B: 精简格式 (去掉版本号) ---
    headers_b = {"x-api-key": API_KEY, "content-type": "application/json"}
    run_request_case("精简格式 (去掉 anthropic-version)", headers_b, data_a)

    # --- 方案 C: 检查 Base URL 是否需要修正 ---
    # 有些京东云接口其实是 OpenAI 格式，地址应该是 /v1/chat/completions
    print(
        "\n💡 建议同时检查地址是否应为: "
        "https://modelservice.jdcloud.com/v1/chat/completions"
    )


if __name__ == "__main__":
    main()
