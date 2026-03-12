# 决策引擎

决策模块位于 `audio_agent/decision/`，负责把分析指标转成可执行动作。

## 核心流程

`DecisionEngine.process(metrics)` 执行三步：

1. `RuleSet.evaluate(metrics)`：根据规则生成候选动作
2. `Policy.select(candidates, metrics)`：按策略筛选动作
3. `ActionExecutor.execute(action)`：执行并记录结果

## 模块说明

### `rules.py`

- `Rule(name, predicate, action)`：单条规则
- `RuleSet`：规则容器，支持 `add` 和 `evaluate`
- 匹配成功后动作格式会携带触发规则名：`{"rule": ..., ...}`

### `policies.py`

- `BasePolicy`：策略接口
- `SimplePolicy(max_actions=3)`：按 `priority` 降序，返回前 N 个动作

### `actions.py`

- `Action(name, params)`：动作对象
- `ActionExecutor`：当前实现为“记录执行历史”，便于后续替换为真实系统调用

### `engine.py`

- `DecisionEngine`：组合规则、策略、执行器，并对外提供统一入口

## 最小示例

```python
from audio_agent.decision.engine import DecisionEngine
from audio_agent.decision.rules import Rule

engine = DecisionEngine()

engine.rules.add(
    Rule(
        name="high_peak",
        predicate=lambda m: m.get("peak_db", -120) > -1,
        action={"name": "reduce_gain", "params": {"db": -3}, "priority": 10},
    )
)

results = engine.process({"peak_db": -0.2})
print(results)
```

## 输入指标建议

建议在 `metrics` 中使用稳定字段名，避免规则分散：

- `rms_db`
- `peak_db`
- `dynamic_range_db`
- `latency_seconds`

## 扩展建议

- 为 `ActionExecutor` 增加幂等与回滚机制
- 为策略增加上下文状态（设备类型、历史结果）
- 将规则配置外置（YAML/JSON）以便非代码维护
