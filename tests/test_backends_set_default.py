import os
import sys
import types

import pytest


def test_coreaudio_set_default_unit(monkeypatch):
    """Unit test for CoreAudioBackend.set_default_input/output using monkeypatch.

    This test does not require macOS frameworks because it patches the
    module-level helpers and AVFoundation flag to force the fallback path.
    """
    try:
        from audio_agent.hardware.backends import coreaudio_backend as cb_mod
    except Exception:
        pytest.skip("coreaudio_backend import failed")

    # Create an instance without calling __init__ to avoid runtime checks
    inst = cb_mod.CoreAudioBackend.__new__(cb_mod.CoreAudioBackend)

    called = {}

    class DummyUtil:
        @staticmethod
        def set_default_device(uid, mode="input"):
            called["args"] = (uid, mode)
            return True

    # Force AVFoundation to None so code will use _coreaudio_util fallback
    monkeypatch.setattr(cb_mod, "AVFoundation", None)
    monkeypatch.setattr(cb_mod, "_coreaudio_util", DummyUtil)

    assert inst.set_default_input("fake-uid") is True
    assert called.get("args") == ("fake-uid", "input")

    called.clear()
    assert inst.set_default_output("fake-uid") is True
    assert called.get("args") == ("fake-uid", "output")


def test_windows_set_default_unit(monkeypatch):
    """Unit test for WindowsBackend.set_default_input/output using monkeypatch."""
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

    # sd style id mapping branch: monkeypatch sd to provide query_devices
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
def test_coreaudio_integration_real_change():
    """Optional integration test that will actually attempt to set the default device.

    To run locally on macOS: set RUN_PLATFORM_INTEGRATION=1 and ensure AVFoundation
    or sounddevice is available. This test will change system default and may
    require user privileges.
    """
    from audio_agent.hardware.backends.coreaudio_backend import CoreAudioBackend

    cb = CoreAudioBackend()
    dev = cb.get_default_input()
    assert dev is not None
    # Attempt to set the same device as default (idempotent), should return True
    assert cb.set_default_input(dev.get("id")) is True


@pytest.mark.skipif(
    sys.platform != "win32" or os.environ.get("RUN_PLATFORM_INTEGRATION") != "1",
    reason="Windows integration test",
)
def test_windows_integration_real_change():
    from audio_agent.hardware.backends.windows_backend import WindowsBackend

    wb = WindowsBackend()
    dev = wb.get_default_output()
    assert dev is not None
    assert wb.set_default_output(dev.get("id") or dev.get("name")) is True
