import pytest

from audio_agent.hardware.capabilities import get_hardware_capabilities
from audio_agent.mcp.hardware_capabilities import (
    get_hardware_capabilities as legacy_get_hardware_capabilities,
)


@pytest.mark.compat
def test_hardware_capabilities_shape():
    caps = get_hardware_capabilities()
    assert isinstance(caps, dict)
    assert "platform" in caps
    assert "backends" in caps
    assert isinstance(caps["backends"], dict)

    for key in ["coreaudio", "windows", "linux", "sounddevice", "mock"]:
        assert key in caps["backends"]
        item = caps["backends"][key]
        assert "available" in item
        assert "set_default_input" in item
        assert "set_default_output" in item


@pytest.mark.compat
def test_mcp_shim_points_to_canonical_module():
    assert legacy_get_hardware_capabilities is get_hardware_capabilities
