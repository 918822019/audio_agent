# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/hardware/stream_demo.py
"""示例：使用 `BufferedInputStream` 与 `MockBackend` 验证回调/后台读取逻辑。"""

import sys
from pathlib import Path
import time


# 函数 `_ensure_project_root_on_path`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


# 函数 `print_callback`：自动注释模板，需补充详细说明（Google 风格）。
def print_callback(data):
    try:
        import numpy as np

        if isinstance(data, np.ndarray):
            print("callback got", data.shape)
        else:
            print("callback got (len)", len(data))
    except Exception:
        print("callback got data")


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    from audio_agent.hardware import MockBackend
    from audio_agent.hardware.streams import BufferedInputStream

    backend = MockBackend()
    dev = backend.get_default_input()["id"]
    s = BufferedInputStream(
        backend=backend,
        device_id=dev,
        samplerate=48000,
        channels=2,
        frames_per_buffer=256,
        callback=print_callback,
    )
    s.start()
    time.sleep(0.2)
    s.stop()


if __name__ == "__main__":
    main()
