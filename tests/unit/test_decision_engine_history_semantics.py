# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_decision_engine_history_semantics.py
from audio_agent.judgement.engine import DecisionEngine
from audio_agent.judgement.rules import Rule, RuleSet
from audio_agent.judgement.policies import SimplePolicy
from audio_agent.judgement.context import DecisionContext


# 函数 `test_engine_history_has_timestamp_request_trace_status_latency`：自动注释模板，需补充详细说明（Google 风格）。
def test_engine_history_has_timestamp_request_trace_status_latency():
    class DummyExecutor:
        def __init__(self):
            self.history = []

        def execute(self, action, options=None):
            class R:
                name = action.get("name", "unknown")
                params = action.get("params", {})

            self.history.append(R())
            return self.history[-1]

    rs = RuleSet()
    rs.add(
        Rule(
            "high_rms",
            lambda m: m.get("rms_db", -100) > -20,
            {"name": "reduce_gain", "params": {"db": -2}, "priority": 10},
        )
    )
    engine = DecisionEngine(
        rules=rs, policy=SimplePolicy(max_actions=1), executor=DummyExecutor()
    )

    ctx = DecisionContext(
        metrics={"rms_db": -10},
        config={"exec_options": {"request_id": "rid-1", "trace_id": "tid-1"}},
    )

    out = engine.process({"rms_db": -10}, context=ctx)
    assert len(out) == 1
    assert len(ctx.history) >= 1

    h = ctx.history[-1]
    assert isinstance(h.get("timestamp"), (int, float))
    assert isinstance(h.get("time"), (int, float))
    assert h.get("request_id") == "rid-1"
    assert h.get("trace_id") == "tid-1"
    assert h.get("status") == "succeeded"
    assert isinstance(h.get("latency_ms"), (int, float))
    assert isinstance(h.get("action"), dict)
    assert h["action"].get("name") == "reduce_gain"


# 函数 `test_engine_history_records_failed_status_when_executor_raises`：自动注释模板，需补充详细说明（Google 风格）。
def test_engine_history_records_failed_status_when_executor_raises():
    class FailingExecutor:
        def execute(self, action, options=None):
            raise RuntimeError("boom")

    rs = RuleSet()
    rs.add(
        Rule(
            "r1",
            lambda m: True,
            {"name": "do_fail", "params": {}, "priority": 1},
        )
    )
    engine = DecisionEngine(
        rules=rs, policy=SimplePolicy(max_actions=1), executor=FailingExecutor()
    )

    ctx = DecisionContext(
        metrics={},
        config={"exec_options": {"request_id": "rid-f", "trace_id": "tid-f"}},
    )

    try:
        engine.process({}, context=ctx)
        assert False, "should raise"
    except RuntimeError:
        pass

    assert len(ctx.history) >= 1
    h = ctx.history[-1]
    assert h.get("status") == "failed"
    assert h.get("request_id") == "rid-f"
    assert h.get("trace_id") == "tid-f"
    assert isinstance(h.get("timestamp"), (int, float))
    assert isinstance(h.get("latency_ms"), (int, float))
