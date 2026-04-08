# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_backends_set_default.py
import os
import sys
import types

import pytest


# 函数 `test_coreaudio_set_default_unit`：自动注释模板，需补充详细说明（Google 风格）。
def test_coreaudio_set_default_unit(monkeypatch):
    """用于 CoreAudioBackend.set_default_input/output 的单元测试。

    本测试通过 monkeypatch 强制走回退分支，不依赖 macOS 框架。
    """
    try:
        from audio_agent.hardware.backends import coreaudio_backend as cb_mod
    except Exception:
        pytest.skip("coreaudio_backend import failed")

    # 不调用 __init__ 直接构造实例，避免运行期环境检查
    inst = cb_mod.CoreAudioBackend.__new__(cb_mod.CoreAudioBackend)

    called = {}

    class DummyUtil:
        @staticmethod
        def set_default_device(uid, mode="input"):
            called["args"] = (uid, mode)
            return True

    # 强制 AVFoundation 为 None，确保代码走 _coreaudio_util 回退分支
    monkeypatch.setattr(cb_mod, "AVFoundation", None)
    monkeypatch.setattr(cb_mod, "_coreaudio_util", DummyUtil)

    assert inst.set_default_input("fake-uid") is True
    assert called.get("args") == ("fake-uid", "input")

    called.clear()
    assert inst.set_default_output("fake-uid") is True
    assert called.get("args") == ("fake-uid", "output")


# 函数 `test_windows_set_default_unit`：自动注释模板，需补充详细说明（Google 风格）。
def test_windows_set_default_unit(monkeypatch):
    """用于 WindowsBackend.set_default_input/output 的单元测试。"""
    try:
        from audio_agent.hardware.backends import windows_backend as wb_mod
    except Exception:
        pytest.skip("windows_backend import failed")

    inst = wb_mod.WindowsBackend.__new__(wb_mod.WindowsBackend)

    called = {}

    class DummyWin:
        @staticmethod
        def set_default_device(dev, mode="output"):
            called["args"] = (dev, mode)
            return True

    monkeypatch.setattr(wb_mod, "_windows_util", DummyWin)

    # 覆盖 sd 风格 id 映射分支：mock sd.query_devices
    fake_sd = types.SimpleNamespace()
    fake_sd.query_devices = lambda idx: {"name": "Fake Device %d" % idx}
    monkeypatch.setattr(wb_mod, "sd", fake_sd)

    assert inst.set_default_input("sd:1:Fake Device") is True
    assert called.get("args")[1] == "input"

    called.clear()
    assert inst.set_default_output("sd:2:Fake Device") is True
    assert called.get("args")[1] == "output"


@pytest.mark.skipif(
    sys.platform != "darwin" or os.environ.get("RUN_PLATFORM_INTEGRATION") != "1",
    reason="macOS integration test",
)
# 函数 `test_coreaudio_integration_real_change`：自动注释模板，需补充详细说明（Google 风格）。
def test_coreaudio_integration_real_change():
    """可选集成测试：会实际尝试设置系统默认设备。

    在 macOS 本地运行需设置 RUN_PLATFORM_INTEGRATION=1，且 AVFoundation
    或 sounddevice 可用。该测试会修改系统默认设备，可能需要用户权限。
    """
    from audio_agent.hardware.backends.coreaudio_backend import CoreAudioBackend

    cb = CoreAudioBackend()
    dev = cb.get_default_input()
    assert dev is not None
    # 尝试将当前默认设备再次设为默认（幂等），应返回 True
    assert cb.set_default_input(dev.get("id")) is True


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("RUN_PLATFORM_INTEGRATION") != "1",
    reason="Windows integration test",
)
# 函数 `test_windows_integration_real_change`：自动注释模板，需补充详细说明（Google 风格）。
def test_windows_integration_real_change():
    from audio_agent.hardware.backends.windows_backend import WindowsBackend

    wb = WindowsBackend()
    dev = wb.get_default_output()
    assert dev is not None
    assert wb.set_default_output(dev.get("id") or dev.get("name")) is True
