# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/request_tools/audio_tune.py
import requests
import base64
import os
from pathlib import Path

# 配置参数
URL = "http://127.0.0.1:9000/audio/tune"  # 请根据实际地址修改
ASSET_ROOT = Path(__file__).resolve().parents[1] / "assets" / "demo_audio"
AUDIO_FILE_PATH = ASSET_ROOT / "1.wav"


def test_audio_tune():
    # 准备表单数据 (Form Data)
    # 注意：即使是布尔值或整数，在 multipart 表单中通常也以字符串形式传输
    """测试audio tune。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    payload = {
        "mode": "agent",
        "max_steps": "5",
        "min_step_ms": "120",
        "prompt": "请帮我调优这段音频的噪音，让人声更清晰",
        "use_llm": "true",
        "llm_api_key": os.getenv("JD_UPSTREAM_API_KEY", ""),
        "request_id": "",  # 留空则后端会自动生成 UUID
        "trace_id": "",
    }

    # 准备文件数据
    try:
        with open(AUDIO_FILE_PATH, "rb") as f:
            files = {"file": (AUDIO_FILE_PATH.name, f, "audio/wav")}

            print(f"正在发送请求到: {URL}...")
            response = requests.post(URL, data=payload, files=files)

        # 检查响应状态
        if response.status_code == 200:
            result = response.json()
            print("请求成功！")
            print(f"Request ID: {result.get('request_id')}")

            # 处理返回的音频
            audio_b64 = result.get("audio_base64")
            if audio_b64:
                # 解码并保存音频预览或完整音频
                audio_data = base64.b64decode(audio_b64)
                output_filename = "tuned_output.wav"
                with open(output_filename, "wb") as out_f:
                    out_f.write(audio_data)
                print(f"调优后的音频已保存至: {output_filename}")

            # 打印一些摘要信息
            print(f"执行步骤数: {len(result.get('history', []))}")
            print(f"动作列表: {result.get('actions', [])}")
        else:
            print(f"请求失败，状态码: {response.status_code}")
            print(f"错误信息: {response.text}")

    except FileNotFoundError:
        print(f"错误: 找不到文件 {AUDIO_FILE_PATH}")
    except Exception as e:
        print(f"发生异常: {e}")


if __name__ == "__main__":
    test_audio_tune()
