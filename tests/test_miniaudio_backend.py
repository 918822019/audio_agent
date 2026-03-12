import pytest

try:
    import miniaudio  # type: ignore

    HAS_MINIAUDIO = True
except Exception:
    HAS_MINIAUDIO = False


from audio_agent.hardware.backends.miniaudio_virtual import MiniaudioVirtualBackend


@pytest.mark.skipif(not HAS_MINIAUDIO, reason="miniaudio not installed")
def test_miniaudio_virtual_basic():
    mb = MiniaudioVirtualBackend()
    devices = list(mb.list_devices())
    assert len(devices) >= 1

    default_in = mb.get_default_input()
    assert default_in is not None

    default_out = mb.get_default_output()
    assert default_out is not None

    assert mb.supports_sample_rate(default_in.get("id"), 48000)


@pytest.mark.skipif(not HAS_MINIAUDIO, reason="miniaudio not installed")
def test_miniaudio_virtual_stream_read():
    mb = MiniaudioVirtualBackend()
    default_in = mb.get_default_input()
    stream = mb.open_input_stream(default_in.get("id"), samplerate=48000, channels=1)
    with stream as s:
        data = s.read(64)
        assert data is not None
