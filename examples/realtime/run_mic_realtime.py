# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/realtime/run_mic_realtime.py
"""实时麦克风演示：从真实麦克风读取并打印 RMS dB 与频带能量。

注意：默认使用项目内已有的 `SoundDeviceBackend`（更可靠）。
如果你确实需要 `miniaudio` 实现，我可以随后替换。

运行：
    PYTHONPATH=$PWD python examples/run_mic_realtime.py
"""

import sys
from pathlib import Path
import time
import numpy as np


# 函数 `_ensure_project_root_on_path`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


# 函数 `run_mic_realtime`：自动注释模板，需补充详细说明（Google 风格）。
def run_mic_realtime(frames_per_block=4800):
    import sounddevice as sd  # type: ignore[import-untyped]

    from audio_agent.analysis.dynamics import rms_db
    from audio_agent.analysis.features import band_levels_db
    from audio_agent.hardware.backends.sounddevice_backend import (
        SoundDeviceBackend,
    )

    # 尝试优先选择 macOS 内置麦克风（名称包含 Built-in、内置 等）
    dev_info = None
    for idx, d in enumerate(sd.query_devices()):
        name = d.get("name", "") or d.get("device", "")
        if d.get("max_input_channels", 0) > 0 and (
            "built-in" in name.lower() or "built in" in name.lower() or "内置" in name
        ):
            dev_info = (idx, d)
            break

    hw = SoundDeviceBackend()
    if dev_info is None:
        dev = hw.get_default_input()
        if dev is None:
            print("No default input device found")
            return
        device_index = dev.get("index", dev.get("id"))
        device_name = dev.get("name")
    else:
        device_index, dev = dev_info
        device_name = dev.get("name")

    print(f"Using device: {device_name} id={device_index}")
    with hw.open_input_stream(device_index, samplerate=48000, channels=1) as s:
        try:
            while True:
                data = s.read(frames_per_block)[0]
                arr = np.asarray(data).reshape(-1)
                r = rms_db(arr)
                bands = band_levels_db(arr, samplerate=48000)
                band_str = ", ".join(f"{k}:{v:.1f}dB" for k, v in bands.items())
                print(f"RMS: {r:.2f} dB | {band_str}")
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("Stopped")


if __name__ == "__main__":
    run_mic_realtime()
