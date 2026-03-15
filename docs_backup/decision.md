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

当前包含三类策略接口/实现：

- `BasePolicy`：策略接口
- `SimplePolicy(max_actions=3)`：按 `priority` 降序，返回前 N 个动作
- `ContextAwarePolicy(max_actions=3, default_cooldown_seconds=0.0)`：上下文感知策略（Phase 3-1）

#### ContextAwarePolicy 行为说明

`ContextAwarePolicy` 在候选动作筛选时按以下顺序处理：

1. **capabilities 过滤**  
   基于 `context.hw_info.mcp_capabilities` 判断动作是否允许执行。兼容结构：

   - `{"allowed_actions": ["a", "b"]}`
   - `{"actions": {"a": true, "b": false}}`
   - `{"actions": {"a": {"enabled": true}}}`

   未声明时默认放行（保持兼容）。

2. **cooldown 检查**  
   基于 `context.history` 抑制短时间重复动作：

   - 优先读取动作自身 `cooldown`
   - 若未提供，则使用 `default_cooldown_seconds`
   - 历史时间字段兼容读取：`timestamp` / `ts` / `time`

3. **冲突消解（同名动作去重）**  
   对同一 `action.name` 的多个候选，仅保留 `priority` 最高项。

4. **排序与截断**  
   按优先级降序排序，返回前 `max_actions` 条。

> 兼容性说明：当前默认策略仍可保持 `SimplePolicy`，`ContextAwarePolicy` 已具备可灰度接入能力。

### `actions.py`

- `Action(name, params)`：动作对象
- `ActionExecutor`：当前实现为“记录执行历史”，便于后续替换为真实系统调用

## `engine.py`

- `DecisionEngine`：组合规则、策略、执行器，并对外提供统一入口
- 在 Phase 3-3 中，`DecisionEngine.process` 已统一写入结构化 history 记录

### DecisionContext.history 结构化字段（Phase 3-3）

每次动作执行后，`DecisionEngine.process` 会向 `context.history` 追加一条记录。推荐消费以下字段：

- `timestamp`：标准时间戳（秒，float）
- `time`：兼容时间字段（与 `timestamp` 同值，保留给旧逻辑）
- `request_id`：请求级 ID（来自 `exec_options.request_id`）
- `trace_id`：链路级 ID（来自 `exec_options.trace_id`，默认回退 request_id）
- `status`：执行状态，当前为：
  - `succeeded`
  - `failed`
- `latency_ms`：本次执行耗时（毫秒）
- `action`：动作摘要（成功时为执行结果 name/params；失败时保留原始 payload）

示例（成功）：

```json
{
  "timestamp": 1710000000.123,
  "time": 1710000000.123,
  "request_id": "rid-1",
  "trace_id": "tid-1",
  "status": "succeeded",
  "latency_ms": 3.42,
  "action": {
    "name": "reduce_gain",
    "params": {"db": -2}
  }
}
```

示例（失败）：

```json
{
  "timestamp": 1710000001.456,
  "time": 1710000001.456,
  "request_id": "rid-f",
  "trace_id": "tid-f",
  "status": "failed",
  "latency_ms": 1.08,
  "action": {
    "name": "do_fail",
    "params": {}
  }
}
```

> 说明：失败分支也会落 history，便于和审计日志、事件流做统一排障。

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

## 使用 ContextAwarePolicy 示例

```python
from audio_agent.decision import DecisionEngine
from audio_agent.decision.rules import Rule, RuleSet
from audio_agent.decision.policies import ContextAwarePolicy
from audio_agent.decision.context import DecisionContext

rules = RuleSet()
rules.add(
    Rule(
        name="r1",
        predicate=lambda m: m.get("rms_db", -999) < -55,
        action={"name": "increase_gain", "priority": 10, "cooldown": 2.0},
    )
)

engine = DecisionEngine(rules=rules, policy=ContextAwarePolicy(max_actions=2))

ctx = DecisionContext(
    metrics={"rms_db": -60},
    history=[{"action": {"name": "increase_gain"}, "timestamp": 1710000000.0}],
    hw_info={"mcp_capabilities": {"allowed_actions": ["increase_gain"]}},
)

out = engine.process({"rms_db": -60}, context=ctx)
print(out)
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
