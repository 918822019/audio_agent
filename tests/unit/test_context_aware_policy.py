# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_context_aware_policy.py
from audio_agent.judgement.context import DecisionContext, RuleResult
from audio_agent.judgement.policies import ContextAwarePolicy


# 函数 `_rr`：自动注释模板，需补充详细说明（Google 风格）。
def _rr(name: str, priority: int, cooldown: float | None = None) -> RuleResult:
    action = {"name": name, "priority": priority}
    if cooldown is not None:
        action["cooldown"] = cooldown
    return RuleResult(
        rule=f"rule_{name}_{priority}",
        action=action,
        priority=priority,
        cooldown=cooldown,
        meta={},
    )


# 函数 `test_context_aware_policy_cooldown_blocks_recent_same_action`：自动注释模板，需补充详细说明（Google 风格）。
def test_context_aware_policy_cooldown_blocks_recent_same_action():
    policy = ContextAwarePolicy(max_actions=5, default_cooldown_seconds=0.0)

    now_ts = 1000.0
    ctx = DecisionContext(
        metrics={},
        timestamp=now_ts,
        history=[
            {"timestamp": now_ts - 1.0, "action": {"name": "reduce_gain"}},
        ],
        hw_info={},
    )

    candidates = [
        _rr("reduce_gain", priority=10, cooldown=5.0),  # 应被 cooldown 拦截
        _rr("increase_presence", priority=8, cooldown=0.0),  # 应保留
    ]

    selected = policy.select(candidates, ctx)
    names = [x.action["name"] for x in selected]

    assert "reduce_gain" not in names
    assert "increase_presence" in names


# 函数 `test_context_aware_policy_capabilities_filter_blocks_unsupported`：自动注释模板，需补充详细说明（Google 风格）。
def test_context_aware_policy_capabilities_filter_blocks_unsupported():
    policy = ContextAwarePolicy(max_actions=5)

    ctx = DecisionContext(
        metrics={},
        timestamp=2000.0,
        history=[],
        hw_info={
            "mcp_capabilities": {
                "allowed_actions": ["allowed_action"],
            }
        },
    )

    candidates = [
        _rr("allowed_action", priority=5),
        _rr("blocked_action", priority=99),
    ]

    selected = policy.select(candidates, ctx)
    names = [x.action["name"] for x in selected]

    assert names == ["allowed_action"]


# 函数 `test_context_aware_policy_conflict_resolution_keeps_highest_priority`：自动注释模板，需补充详细说明（Google 风格）。
def test_context_aware_policy_conflict_resolution_keeps_highest_priority():
    policy = ContextAwarePolicy(max_actions=5)

    ctx = DecisionContext(
        metrics={},
        timestamp=3000.0,
        history=[],
        hw_info={},
    )

    candidates = [
        _rr("same_action", priority=3),
        _rr("same_action", priority=11),
        _rr("other_action", priority=7),
    ]

    selected = policy.select(candidates, ctx)
    # 应先按优先级降序，且 same_action 只保留 priority=11
    assert len([x for x in selected if x.action["name"] == "same_action"]) == 1
    top = selected[0]
    assert top.action["name"] == "same_action"
    assert int(top.priority) == 11
