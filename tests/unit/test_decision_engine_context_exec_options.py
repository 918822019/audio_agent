# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_decision_engine_context_exec_options.py
from audio_agent.judgement.engine import DecisionEngine
from audio_agent.judgement.rules import Rule, RuleSet
from audio_agent.judgement.policies import SimplePolicy
from audio_agent.judgement.context import DecisionContext


# 函数 `test_engine_process_passes_exec_options_to_executor`：自动注释模板，需补充详细说明（Google 风格）。
def test_engine_process_passes_exec_options_to_executor():
    captured = {"options": None, "action": None}

    class DummyExecutor:
        def __init__(self):
            self.history = []

        def execute(self, action, options=None):
            captured["action"] = action
            captured["options"] = options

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
        config={"exec_options": {"request_id": "ctx-rid", "timeout_ms": 999}},
    )

    out = engine.process({"rms_db": -10}, context=ctx)

    assert len(out) == 1
    assert captured["action"]["name"] == "reduce_gain"
    assert captured["options"]["request_id"] == "ctx-rid"
    assert captured["options"]["timeout_ms"] == 999
