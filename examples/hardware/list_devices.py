# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/hardware/list_devices.py
"""示例：列出设备（演示如何使用硬件抽象层）。"""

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
    from audio_agent.hardware import MockBackend, SoundDeviceBackend

    print("--- 使用 MockBackend ---")
    mock = MockBackend()
    for d in mock.list_devices():
        print(d)

    print("\n--- 使用 SoundDeviceBackend（如果可用） ---")
    try:
        sd_backend = SoundDeviceBackend()
        for d in sd_backend.list_devices():
            print(d)
    except Exception as e:
        print("sounddevice 后端不可用：", e)


if __name__ == "__main__":
    main()
