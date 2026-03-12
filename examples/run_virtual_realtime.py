"""实时演示：使用 MiniaudioVirtualBackend 产生信号并打印 RMS dB 与频带能量。

运行：
    PYTHONPATH=$PWD python examples/run_virtual_realtime.py

按 Ctrl+C 停止。
"""

import time
import numpy as np

from audio_agent.hardware.backends.miniaudio_virtual import MiniaudioVirtualBackend
from audio_agent.analysis.dynamics import rms_db
from audio_agent.analysis.metrics import band_levels_db


def run_realtime(waveform="sine", amplitude=0.1, freq=1000.0, frames_per_block=4800):
    mb = MiniaudioVirtualBackend(waveform=waveform, amplitude=amplitude, freq=freq)
    dev = mb.get_default_input()
    print(f"Using device: {dev.get('name')} id={dev.get('id')}")
    with mb.open_input_stream(dev["id"], samplerate=48000, channels=1) as s:
        try:
            while True:
                data = s.read(frames_per_block)
                arr = np.asarray(data).reshape(-1)
                r = rms_db(arr)
                bands = band_levels_db(arr, samplerate=48000)
                # 简短显示
                band_str = ", ".join(f"{k}:{v:.1f}dB" for k, v in bands.items())
                print(f"RMS: {r:.2f} dB | {band_str}")
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("Stopped")


if __name__ == "__main__":
    # 你可以修改下面的参数来观察变化
    run_realtime(waveform="sine", amplitude=0.1, freq=1000.0)
