# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/llm_models/analyze.py
import base64
import requests
import json
import os

# 配置参数 (完全保留你的设置)
API_URL = os.getenv(
    "JD_ANALYZE_API_URL",
    "https://modelservice.jdcloud.com/v1/chat/completions",
)
API_KEY = os.getenv("JD_UPSTREAM_API_KEY", "")
MODEL = os.getenv("JD_ANALYZE_MODEL", "Gemini-2.5-pro")


# 函数 `encode_audio_to_base64`：自动注释模板，需补充详细说明（Google 风格）。
def encode_audio_to_base64(file_path):
    """将音频文件转换为 Base64 字符串"""
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"文件不存在: {file_path}")
    with open(file_path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


def analyze_yujie_voice(audio1_path, audio2_path):
    """执行 `analyze_yujie_voice` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        audio1_path (Any): 参数说明。
        audio2_path (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not API_KEY:
        return "缺少 JD_UPSTREAM_API_KEY，请先配置环境变量。"

    # 转换音频
    try:
        audio1_base64 = encode_audio_to_base64(audio1_path)
        audio2_base64 = encode_audio_to_base64(audio2_path)
    except Exception as e:
        return f"读取音频失败: {str(e)}"

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {API_KEY}",
    }

    # 【核心修改】修正多模态消息体结构
    # 大多数兼容 Gemini/GPT-4o 的接口，音频/图片需放在 image_url 或 file 对象中，并指定 mime_type
    payload = {
        "model": MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "你是一位专业的声优导演，擅长分析人声的性格特质。"
                    "你需要从音色成熟度、共鸣方式（如胸腔共鸣）、"
                    "语调掌控力、以及是否具备'御姐'那种高冷且富有掌控力"
                    "的气场来分析音频。"
                ),
            },
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": "请对比这两个音频。告诉我哪一个更符合‘御姐’的设定，并给出详细的专业点评。",
                    },
                    {
                        "type": "audio_url",
                        "audio_url": {
                            "url": (f"data:audio/wav;base64,{audio1_base64}")
                        },
                    },
                    {
                        "type": "audio_url",
                        "audio_url": {"url": f"data:audio/wav;base64,{audio2_base64}"},
                    },
                ],
            },
        ],
        "temperature": 0.5,
        # 增加超时和最大token设置，防止音频分析被截断
        "max_tokens": 10240,
    }

    try:
        # 增加超时时间，因为音频处理较慢
        response = requests.post(
            API_URL, headers=headers, data=json.dumps(payload), timeout=120
        )
        response.raise_for_status()
        result = response.json()

        # 兼容不同的返回结构
        if "choices" in result and len(result["choices"]) > 0:
            return result["choices"][0]["message"]["content"]
        else:
            return f"API 返回格式异常: {json.dumps(result, ensure_ascii=False)}"

    except requests.exceptions.Timeout:
        return "请求超时：音频文件可能过大或服务器处理缓慢。"
    except requests.exceptions.RequestException as e:
        return f"网络请求失败: {str(e)}"
    except Exception as e:
        return f"调用失败: {str(e)}"


if __name__ == "__main__":
    file1 = "1.wav"
    file2 = "2.wav"

    if not os.path.exists(file1) or not os.path.exists(file2):
        print(f"错误：请确保当前目录下存在 {file1} 和 {file2}")
    else:
        print("正在让 AI 听取并分析中，请稍候...\n")
        analysis_report = analyze_yujie_voice(file1, file2)
        print("--- 专家分析报告 ---")
        print(analysis_report)
