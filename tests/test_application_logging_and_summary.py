import logging

from audio_agent.app.application import Application
from audio_agent.app.models import ApplicationSettings


def test_application_log_capture_and_clear():
    settings = ApplicationSettings(capture_logs=True, auto_open_streams=False, log_buffer_size=20)
    app = Application(settings=settings)

    app.start()
    logging.getLogger("test.logger").info("hello-log-capture")
    app.stop()

    logs = app.get_logs(limit=50)
    assert isinstance(logs, list)
    assert any("hello-log-capture" in (x.get("msg") or "") for x in logs)

    app.clear_logs()
    assert app.get_logs(limit=10) == []


def test_application_summary_has_expected_keys():
    app = Application()
    s = app.summary()
    assert "status" in s
    assert "has_hardware" in s
    assert "has_analysis" in s
    assert "has_decision" in s
    assert "probe_info" in s
