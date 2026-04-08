# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/request_tools/ab_judge.py
import requests
import io
import wave
import struct
import math
import os
from pathlib import Path

# 配置项
BASE_URL = "http://localhost:8009"
ENDPOINT = "/audio/ab_judge"
URL = f"{BASE_URL}{ENDPOINT}"
ASSET_ROOT = Path(__file__).resolve().parents[1] / "assets" / "demo_audio"


def _demo_audio_path(filename: str) -> Path:
    """执行 `_demo_audio_path` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        filename (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return ASSET_ROOT / filename


# 函数 `generate_test_wav`：自动注释模板，需补充详细说明（Google 风格）。
def generate_test_wav(duration_sec=2, frequency=440, filename_prefix="test"):
    """
    生成一个简单的 WAV 音频字节流用于测试。
    如果没有真实文件，可以用这个函数动态生成。
    """
    sample_rate = 44100
    n_samples = int(sample_rate * duration_sec)

    # 生成正弦波数据
    samples = []
    for i in range(n_samples):
        t = i / sample_rate
        # 简单的正弦波: amplitude * sin(2 * pi * freq * t)
        val = 32767 * math.sin(2 * math.pi * frequency * t)
        samples.append(int(val))

    # 写入内存中的 WAV 文件
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as wav_file:
        wav_file.setnchannels(1)  # 单声道
        wav_file.setsampwidth(2)  # 2 bytes (16-bit)
        wav_file.setframerate(sample_rate)
        # 打包为二进制
        wav_file.writeframes(struct.pack(f"{n_samples}h", *samples))

    buffer.seek(0)
    return buffer, f"{filename_prefix}_{frequency}hz.wav"


def run_ab_judge_test():
    """运行ab judge test。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    print(f"正在向 {URL} 发送请求...")

    # 方案 B: 动态生成两个不同的测试音频 (频率不同，模拟 before/after 变化)
    # print("生成测试音频文件...")
    # before_buf, before_name = generate_test_wav(
    #     frequency=440,
    #     filename_prefix="before",
    # )
    # after_buf, after_name = generate_test_wav(
    #     frequency=445,
    #     filename_prefix="after",
    # )  # 频率微调模拟变化
    #
    # files_data = {
    #     'before_file': (before_name, before_buf, 'audio/wav'),
    #     'after_file': (after_name, after_buf, 'audio/wav'),
    # }

    # 2. 准备表单数据
    data_payload = {
        "prompt": "分析哪一段音频更加御姐一下，给出完整的原因解释。",
        "mime_type": "audio/wav",
        "llm_api_key": os.getenv("JD_UPSTREAM_API_KEY", ""),
        "request_id": "py-req-test-001",
        "trace_id": "py-trace-test-001",
    }

    before_path = _demo_audio_path("1.wav")
    after_path = _demo_audio_path("2.wav")

    try:
        with open(before_path, "rb") as before_fp, open(after_path, "rb") as after_fp:
            files_data = {
                "before_file": ("before.wav", before_fp, "audio/wav"),
                "after_file": ("after.wav", after_fp, "audio/wav"),
            }

            # 3. 发送 POST 请求
            # requests 库会自动处理 multipart/form-data 的 boundary
            response = requests.post(URL, files=files_data, data=data_payload)

        # 4. 处理响应
        print("-" * 40)
        print(f"状态码: {response.status_code}")

        if response.status_code == 200:
            print("✅ 请求成功!")
            try:
                result_json = response.json()
                # 美化打印 JSON
                import json

                print(json.dumps(result_json, indent=2, ensure_ascii=False))
            except ValueError:
                print("响应内容 (非 JSON):", response.text)
        else:
            print(f"❌ 请求失败: {response.status_code}")
            print("错误详情:", response.text)

    except requests.exceptions.ConnectionError:
        print(f"❌ 连接错误: 无法连接到 {BASE_URL}。请确认服务已启动。")
    except FileNotFoundError as e:
        print(f"❌ 样例音频不存在: {e}")
    except Exception as e:
        print(f"❌ 发生异常: {str(e)}")
    finally:
        # 清理：如果使用了 open() 打开的真实文件，需要在这里关闭
        # 本脚本使用 BytesIO，无需手动关闭文件句柄
        pass


if __name__ == "__main__":
    run_ab_judge_test()
