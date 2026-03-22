"""示例：列出设备（演示如何使用硬件抽象层）。"""

import sys
from pathlib import Path


def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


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
