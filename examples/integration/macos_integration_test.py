# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/integration/macos_integration_test.py
"""macOS 集成测试：枚举设备并尝试使用 AVAudioEngineInputStream 读取少量帧。"""

import sys
from pathlib import Path


# 函数 `_ensure_project_root_on_path`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    from audio_agent.hardware.backends.coreaudio_backend import (
        CoreAudioBackend,
    )

    print("Starting macOS integration test")
    try:
        cb = CoreAudioBackend()
    except Exception as e:
        print("CoreAudioBackend init failed:", e)
        sys.exit(2)

    print("Listing up to 10 devices:")
    try:
        for i, d in enumerate(cb.list_devices()):
            print(i, d)
            if i >= 9:
                break
    except Exception as e:
        print("list_devices error:", e)

    default_in = cb.get_default_input()
    print("Default input:", default_in)

    if default_in is None:
        print("No default input device; exiting")
        return

        # 优先使用 backend.open_input_stream（若可用会走 sounddevice）
        dev_index = None
        if isinstance(default_in, dict):
            dev_index = default_in.get("sd_index") or default_in.get("index")

        print(
            "Attempting to open input stream via "
            "CoreAudioBackend.open_input_stream (device index)",
            dev_index,
        )
        try:
            stream = cb.open_input_stream(
                dev_index if dev_index is not None else None,
                samplerate=48000,
                channels=1,
            )
        except Exception as e:
            print("open_input_stream failed:", e)
            stream = None

        if stream is None:
            print("No stream available; exiting")
            return

        try:
            with stream as s:
                print("Stream started, reading 2048 frames...")
                data = s.read(2048, timeout=5.0)
                print("Read result type:", type(data))
                try:
                    import numpy as np

                    if isinstance(data, np.ndarray):
                        print("shape:", data.shape)
                except Exception:
                    print("numpy not available or data not numpy")
        except Exception as e:
            print("Failed to open/read stream:", e)


if __name__ == "__main__":
    main()
