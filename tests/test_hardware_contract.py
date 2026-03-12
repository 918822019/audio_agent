import pytest

from audio_agent.hardware.backends.mock_backend import MockBackend


def test_get_device_info_missing_raises():
    mb = MockBackend()
    with pytest.raises(KeyError):
        mb.get_device_info('nonexistent')


def test_list_devices_yield_dicts():
    mb = MockBackend()
    devices = list(mb.list_devices())
    assert all(isinstance(d, dict) for d in devices)


def test_supports_sample_rate_edge():
    mb = MockBackend()
    default = mb.get_default_input()
    assert mb.supports_sample_rate(default.get('id'), 48000)
    # very different rate should be False
    assert not mb.supports_sample_rate(default.get('id'), 8000)
