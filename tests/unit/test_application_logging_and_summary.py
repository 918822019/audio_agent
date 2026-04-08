# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_application_logging_and_summary.py
import logging

from audio_agent.app.application import Application
from audio_agent.logs import get_logger
from audio_agent.logs import log_info
from audio_agent.app.models import ApplicationSettings


# 函数 `test_application_log_capture_and_clear`：自动注释模板，需补充详细说明（Google 风格）。
def test_application_log_capture_and_clear():
    settings = ApplicationSettings(
        capture_logs=True,
        auto_open_streams=False,
        log_buffer_size=20,
    )
    app = Application(settings=settings)

    app.start()
    logging.getLogger("test.logger").info("hello-log-capture")
    app.stop()

    logs = app.get_logs(limit=50)
    assert isinstance(logs, list)
    assert any("hello-log-capture" in (x.get("msg") or "") for x in logs)

    app.clear_logs()
    assert app.get_logs(limit=10) == []


# 函数 `test_package_logger_integrates_with_application_capture`：自动注释模板，需补充详细说明（Google 风格）。
def test_package_logger_integrates_with_application_capture():
    settings = ApplicationSettings(
        capture_logs=True,
        auto_open_streams=False,
        log_buffer_size=20,
    )
    app = Application(settings=settings)
    package_logger = get_logger("test.package.logger")

    app.start()
    package_logger.info("hello-package-logger")
    app.stop()

    logs = app.get_logs(limit=50)
    assert any("hello-package-logger" in (x.get("msg") or "") for x in logs)


# 函数 `test_package_log_helper_integrates_with_application_capture`：自动注释模板，需补充详细说明（Google 风格）。
def test_package_log_helper_integrates_with_application_capture():
    settings = ApplicationSettings(
        capture_logs=True,
        auto_open_streams=False,
        log_buffer_size=20,
    )
    app = Application(settings=settings)
    package_logger = get_logger("test.package.log-helper")

    app.start()
    log_info(package_logger, "hello-package-log-helper")
    app.stop()

    logs = app.get_logs(limit=50)
    assert any("hello-package-log-helper" in (x.get("msg") or "") for x in logs)


# 函数 `test_application_summary_has_expected_keys`：自动注释模板，需补充详细说明（Google 风格）。
def test_application_summary_has_expected_keys():
    app = Application()
    s = app.summary()
    assert "status" in s
    assert "has_hardware" in s
    assert "has_analysis" in s
    assert "has_decision" in s
    assert "probe_info" in s
