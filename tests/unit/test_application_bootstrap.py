# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_application_bootstrap.py
from audio_agent.app import Application, ApplicationFactory, create_application
from audio_agent.hardware.backends.mock_backend import MockBackend


# 类 `CountingHardware`：自动注释模板，需补充详细说明（Google 风格）。
class CountingHardware:
    def __init__(self):
        self.open_calls = 0
        self.close_calls = 0

    def open_streams(self):
        self.open_calls += 1

    def close_streams(self):
        self.close_calls += 1

    def probe_hardware(self):
        return {"devices": [{"id": "counting"}], "card_models": []}


# 函数 `test_create_application_builds_decision_with_hw_probe`：自动注释模板，需补充详细说明（Google 风格）。
def test_create_application_builds_decision_with_hw_probe():
    app = create_application(hardware=MockBackend())

    assert app.hardware is not None
    assert app.decision is not None
    assert isinstance(app.decision.hw_info, dict)
    assert "devices" in app.decision.hw_info


# 函数 `test_create_application_uses_injected_decision`：自动注释模板，需补充详细说明（Google 风格）。
def test_create_application_uses_injected_decision():
    sentinel = object()
    app = create_application(hardware=MockBackend(), decision=sentinel)

    assert app.decision is sentinel


# 函数 `test_application_lifecycle_is_idempotent`：自动注释模板，需补充详细说明（Google 风格）。
def test_application_lifecycle_is_idempotent():
    hardware = CountingHardware()
    app = Application(hardware=hardware)

    app.start().start()
    app.stop().stop()

    assert app.status == "stopped"
    assert hardware.open_calls == 1
    assert hardware.close_calls == 1


# 函数 `test_application_probe_falls_back_to_hardware_cache`：自动注释模板，需补充详细说明（Google 风格）。
def test_application_probe_falls_back_to_hardware_cache():
    hardware = CountingHardware()
    app = Application(hardware=hardware)

    probe = app.probe_info()

    assert probe["devices"][0]["id"] == "counting"


# 函数 `test_factory_creates_components_with_capabilities_dict`：自动注释模板，需补充详细说明（Google 风格）。
def test_factory_creates_components_with_capabilities_dict():
    factory = ApplicationFactory()

    components = factory.create_components(hardware=MockBackend())

    assert components.hardware is not None
    assert components.decision is not None
    assert isinstance(components.capabilities, dict)
