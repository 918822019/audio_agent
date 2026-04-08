# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_decision_engine.py
from audio_agent.judgement import Rule, RuleSet, SimplePolicy, DecisionEngine


# 函数 `test_ruleset_and_policy`：自动注释模板，需补充详细说明（Google 风格）。
def test_ruleset_and_policy():
    rules = RuleSet()
    rules.add(Rule("r1", lambda m: m.get("x", 0) > 10, {"name": "do_a", "priority": 5}))
    rules.add(Rule("r2", lambda m: m.get("y", 0) < 0, {"name": "do_b", "priority": 1}))

    engine = DecisionEngine(rules=rules, policy=SimplePolicy(max_actions=2))
    results = engine.process({"x": 20, "y": -1})
    assert len(results) == 2
    names = [r.name for r in results]
    assert "do_a" in names and "do_b" in names
