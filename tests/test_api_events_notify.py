import asyncio
import pytest

from audio_agent.api import events as ev


class DummyWS:
    def __init__(self, fail=False):
        self.fail = fail
        self.sent = []

    async def send_json(self, data):
        if self.fail:
            raise RuntimeError("ws broken")
        self.sent.append(data)


@pytest.mark.asyncio
async def test_register_broadcast_unregister():
    ws = DummyWS()
    await ev.register(ws)
    await ev.broadcast({"type": "hello"})
    assert ws.sent[-1]["type"] == "hello"
    await ev.unregister(ws)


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


def test_notify_without_running_loop_is_safe():
    # 在无运行事件循环上下文下，notify 不应抛异常
    ev.notify({"type": "noop"})
    assert True
