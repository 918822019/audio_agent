from audio_agent.judgement import Rule, RuleSet, SimplePolicy, DecisionEngine


def test_ruleset_and_policy():
    rules = RuleSet()
    rules.add(Rule("r1", lambda m: m.get("x", 0) > 10, {"name": "do_a", "priority": 5}))
    rules.add(Rule("r2", lambda m: m.get("y", 0) < 0, {"name": "do_b", "priority": 1}))

    engine = DecisionEngine(rules=rules, policy=SimplePolicy(max_actions=2))
    results = engine.process({"x": 20, "y": -1})
    assert len(results) == 2
    names = [r.name for r in results]
    assert "do_a" in names and "do_b" in names
