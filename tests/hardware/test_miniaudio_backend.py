# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/hardware/test_miniaudio_backend.py
import numpy as np
import pytest

from audio_agent.hardware.backends.miniaudio_virtual import MiniaudioVirtualBackend
from audio_agent.analysis.dynamics import rms_db


# 函数 `test_miniaudio_virtual_signal_levels`：自动注释模板，需补充详细说明（Google 风格）。
def test_miniaudio_virtual_signal_levels():
    # 测试正弦波生成：幅度 0.1 时，RMS 约为 0.1/sqrt(2)
    mb = MiniaudioVirtualBackend(waveform="sine", amplitude=0.1, freq=1000.0)
    default_in = mb.get_default_input()
    stream = mb.open_input_stream(default_in.get("id"), samplerate=48000, channels=1)
    with stream as s:
        data = s.read(4800)  # 0.1 秒
        # data 可能是 numpy 数组，形状类似 (frames, 1)
        arr = np.asarray(data).reshape(-1)
        val_db = rms_db(arr)
        # 期望 RMS dB：20*log10(0.1/sqrt(2)) 约为 -23.01 dB
        assert -25.0 < val_db < -21.0


# 函数 `test_miniaudio_virtual_noise_level`：自动注释模板，需补充详细说明（Google 风格）。
def test_miniaudio_virtual_noise_level():
    # 测试噪声：amplitude 可近似视为 stddev，RMS 约等于 amplitude
    mb = MiniaudioVirtualBackend(waveform="noise", amplitude=0.05)
    default_in = mb.get_default_input()
    stream = mb.open_input_stream(default_in.get("id"), samplerate=48000, channels=1)
    with stream as s:
        data = s.read(4800)
        arr = np.asarray(data).reshape(-1)
        val_db = rms_db(arr)
        # 期望值约为 20*log10(0.05) ≈ -26.02 dB
        assert -28.0 < val_db < -24.0
