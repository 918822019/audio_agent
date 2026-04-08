# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_api_state_runtime.py
from audio_agent.app.runtime import ControllerProxy
from audio_agent.app.runtime import RuntimeStore


# 类 `DummyController`：自动注释模板，需补充详细说明（Google 风格）。
class DummyController:
    def __init__(self, name: str):
        self.name = name
        self.started = False

    def start(self) -> None:
        self.started = True


# 函数 `test_runtime_store_controller_is_lazy`：自动注释模板，需补充详细说明（Google 风格）。
def test_runtime_store_controller_is_lazy() -> None:
    calls: list[str | None] = []

    def fake_factory(*, action_notifier=None):
        calls.append(action_notifier)
        return DummyController(f"controller-{len(calls)}")

    store = RuntimeStore(controller_factory=fake_factory)

    assert calls == []
    assert store.controller.name == "controller-1"
    assert calls == [None]
    assert store.controller.name == "controller-1"
    assert calls == [None]


# 函数 `test_controller_proxy_tracks_rebuilt_controller`：自动注释模板，需补充详细说明（Google 风格）。
def test_controller_proxy_tracks_rebuilt_controller() -> None:
    created: list[DummyController] = []

    def fake_factory(*, action_notifier=None):
        controller = DummyController(f"controller-{len(created) + 1}")
        created.append(controller)
        return controller

    store = RuntimeStore(controller_factory=fake_factory)
    proxy = ControllerProxy(store)

    assert proxy.name == "controller-1"
    proxy.start()
    assert created[0].started is True

    store.rebuild_controller("virtual", {"amplitude": 0.25})

    assert proxy.name == "controller-2"
    assert store.state["backend_mode"] == "virtual"
    assert store.state["backend_config"]["virtual"]["amplitude"] == 0.25
