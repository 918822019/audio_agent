"""示例：使用 `BufferedInputStream` 与 `MockBackend` 验证回调/后台读取逻辑。"""

import time

from audio_agent.hardware import MockBackend
from audio_agent.hardware.streams import BufferedInputStream


def print_callback(data):
    try:
        import numpy as np

        if isinstance(data, np.ndarray):
            print("callback got", data.shape)
        else:
            print("callback got (len)", len(data))
    except Exception:
        print("callback got data")


def main():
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
