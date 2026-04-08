# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/hardware/test_hardware_backends.py
import sys

import pytest

from audio_agent.hardware.backends.mock_backend import MockBackend


# 函数 `test_mock_backend_basic`：自动注释模板，需补充详细说明（Google 风格）。
def test_mock_backend_basic():
    mb = MockBackend()
    devices = list(mb.list_devices())
    assert len(devices) >= 1

    default_in = mb.get_default_input()
    assert default_in is not None

    default_out = mb.get_default_output()
    assert default_out is not None

    # 在默认参数附近，supports_sample_rate 应返回 True
    assert mb.supports_sample_rate(
        default_in.get("id"), 48000
    ) or mb.supports_sample_rate(default_in.get("id"), 48000.0)


# 函数 `test_mock_backend_stream_read`：自动注释模板，需补充详细说明（Google 风格）。
def test_mock_backend_stream_read():
    mb = MockBackend()
    default_in = mb.get_default_input()
    # 打开输入流并读取少量帧
    stream = mb.open_input_stream(default_in.get("id"), samplerate=48000, channels=1)
    with stream as s:
        data = s.read(64)
        # 基础有效性检查：应返回可读数据对象（numpy 数组或列表）
        assert data is not None
