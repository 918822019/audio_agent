# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_api_events_notify.py
import asyncio
import pytest

from audio_agent.api import events as ev


# 类 `DummyWS`：自动注释模板，需补充详细说明（Google 风格）。
class DummyWS:
    def __init__(self, fail=False):
        self.fail = fail
        self.sent = []

    async def send_json(self, data):
        if self.fail:
            raise RuntimeError("ws broken")
        self.sent.append(data)


# 函数 `test_register_broadcast_unregister`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.asyncio
async def test_register_broadcast_unregister():
    ws = DummyWS()
    await ev.register(ws)
    await ev.broadcast({"type": "hello"})
    assert ws.sent[-1]["type"] == "hello"
    await ev.unregister(ws)


# 函数 `test_broadcast_removes_dead_connections`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.asyncio
async def test_broadcast_removes_dead_connections():
    ok = DummyWS()
    bad = DummyWS(fail=True)
    await ev.register(ok)
    await ev.register(bad)

    await ev.broadcast({"type": "t1"})
    # 再广播一次，bad 应该已经被剔除，不影响 ok
    await ev.broadcast({"type": "t2"})

    assert ok.sent[-1]["type"] == "t2"

    await ev.unregister(ok)
    await ev.unregister(bad)


# 函数 `test_notify_without_running_loop_is_safe`：自动注释模板，需补充详细说明（Google 风格）。
def test_notify_without_running_loop_is_safe():
    # 在无运行事件循环上下文下，notify 不应抛异常
    ev.notify({"type": "noop"})
    assert True


# 函数 `test_broadcast_normalizes_required_fields_from_legacy_type`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.asyncio
async def test_broadcast_normalizes_required_fields_from_legacy_type():
    ws = DummyWS()
    await ev.register(ws)
    await ev.broadcast({"type": "legacy_evt", "foo": "bar"})

    msg = ws.sent[-1]
    assert msg["event_type"] == "legacy_evt"
    assert msg["type"] == "legacy_evt"
    assert isinstance(msg.get("ts"), float)
    assert isinstance(msg.get("request_id"), str) and len(msg["request_id"]) > 0
    assert isinstance(msg.get("trace_id"), str) and len(msg["trace_id"]) > 0
    assert msg.get("source") == "api"
    assert isinstance(msg.get("payload"), dict)
    assert msg["payload"].get("foo") == "bar"

    await ev.unregister(ws)


# 函数 `test_broadcast_keeps_explicit_standard_fields`：自动注释模板，需补充详细说明（Google 风格）。
@pytest.mark.asyncio
async def test_broadcast_keeps_explicit_standard_fields():
    ws = DummyWS()
    await ev.register(ws)

    evt = {
        "event_type": "std_evt",
        "request_id": "req-1",
        "trace_id": "trace-1",
        "source": "unit.test",
        "payload": {"a": 1},
        "ts": 123.456,
    }
    await ev.broadcast(evt)
    msg = ws.sent[-1]

    assert msg["event_type"] == "std_evt"
    assert msg["type"] == "std_evt"
    assert msg["request_id"] == "req-1"
    assert msg["trace_id"] == "trace-1"
    assert msg["source"] == "unit.test"
    assert msg["payload"] == {"a": 1}
    assert msg["ts"] == 123.456

    await ev.unregister(ws)
