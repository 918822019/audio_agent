import sys

import pytest

from audio_agent.hardware.backends.mock_backend import MockBackend


def test_mock_backend_basic():
    mb = MockBackend()
    devices = list(mb.list_devices())
    assert len(devices) >= 1

    default_in = mb.get_default_input()
    assert default_in is not None

    default_out = mb.get_default_output()
    assert default_out is not None

    # supports_sample_rate should be True near default
    assert mb.supports_sample_rate(
        default_in.get("id"), 48000
    ) or mb.supports_sample_rate(default_in.get("id"), 48000.0)


def test_mock_backend_stream_read():
    mb = MockBackend()
    default_in = mb.get_default_input()
    # open stream and read a small number of frames
    stream = mb.open_input_stream(default_in.get("id"), samplerate=48000, channels=1)
    with stream as s:
        data = s.read(64)
        # basic sanity: data-like object (numpy array or list)
        assert data is not None
