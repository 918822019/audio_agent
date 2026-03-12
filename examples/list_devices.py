"""示例：列出设备（演示如何使用硬件抽象层）。"""

from audio_agent.hardware import MockBackend, SoundDeviceBackend


def main():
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
