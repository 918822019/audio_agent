# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/realtime/run_virtual_realtime.py
"""实时演示：使用 MiniaudioVirtualBackend 产生信号并打印 RMS dB 与频带能量。

运行：
    PYTHONPATH=$PWD python examples/run_virtual_realtime.py

按 Ctrl+C 停止。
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


# 函数 `run_realtime`：自动注释模板，需补充详细说明（Google 风格）。
def run_realtime(
    waveform="sine",
    amplitude=0.1,
    freq=1000.0,
    frames_per_block=4800,
):
    from audio_agent.analysis.dynamics import rms_db
    from audio_agent.analysis.features import band_levels_db
    from audio_agent.hardware.backends.miniaudio_virtual import (
        MiniaudioVirtualBackend,
    )

    mb = MiniaudioVirtualBackend(
        waveform=waveform,
        amplitude=amplitude,
        freq=freq,
    )
    dev = mb.get_default_input()
    print(f"Using device: {dev.get('name')} id={dev.get('id')}")
    with mb.open_input_stream(dev["id"], samplerate=48000, channels=1) as s:
        try:
            while True:
                data = s.read(frames_per_block)
                arr = np.asarray(data).reshape(-1)
                r = rms_db(arr)
                bands = band_levels_db(arr, samplerate=48000)
                band_str = ", ".join(f"{k}:{v:.1f}dB" for k, v in bands.items())
                print(f"RMS: {r:.2f} dB | {band_str}")
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("Stopped")


if __name__ == "__main__":
    # 你可以修改下面的参数来观察变化
    run_realtime(waveform="sine", amplitude=0.1, freq=1000.0)
