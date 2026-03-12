from audio_agent.app import create_application
from audio_agent.hardware.backends.mock_backend import MockBackend


def test_create_application_builds_decision_with_hw_probe():
    app = create_application(hardware=MockBackend())

    assert app.hardware is not None
    assert app.decision is not None
    assert isinstance(app.decision.hw_info, dict)
    assert "devices" in app.decision.hw_info


def test_create_application_uses_injected_decision():
    sentinel = object()
    app = create_application(hardware=MockBackend(), decision=sentinel)

    assert app.decision is sentinel
