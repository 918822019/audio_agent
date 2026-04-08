# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/hardware/test_hardware_contract.py
import pytest

from audio_agent.hardware.backends.mock_backend import MockBackend


# 函数 `test_get_device_info_missing_raises`：自动注释模板，需补充详细说明（Google 风格）。
def test_get_device_info_missing_raises():
    mb = MockBackend()
    with pytest.raises(KeyError):
        mb.get_device_info("nonexistent")


# 函数 `test_list_devices_yield_dicts`：自动注释模板，需补充详细说明（Google 风格）。
def test_list_devices_yield_dicts():
    mb = MockBackend()
    devices = list(mb.list_devices())
    assert all(isinstance(d, dict) for d in devices)


# 函数 `test_supports_sample_rate_edge`：自动注释模板，需补充详细说明（Google 风格）。
def test_supports_sample_rate_edge():
    mb = MockBackend()
    default = mb.get_default_input()
    assert mb.supports_sample_rate(default.get("id"), 48000)
    # 与默认采样率差异较大时应返回 False
    assert not mb.supports_sample_rate(default.get("id"), 8000)
