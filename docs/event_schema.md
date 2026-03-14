# Event Schema（Phase 1/Phase 2/Phase 2.5/Phase 3）

本文档定义统一事件结构，用于：

- WebSocket 广播（`/ws/agent`）
- 执行器 notifier 事件
- API 侧同步通知链路

目标：统一结构，保证可观测性与前后端消费一致性。

---

## 1. 标准事件结构

所有事件应归一化为如下 JSON 结构：

```json
{
  "event_type": "action_executed",
  "type": "action_executed",
  "ts": 1730000000.123,
  "request_id": "req_xxx",
  "trace_id": "trace_xxx",
  "source": "decision.executor",
  "payload": {}
}
```

字段说明：

- `event_type`（string，稳定字段）  
  - 事件类型主字段。
- `type`（string，兼容字段）  
  - 与 `event_type` 同值，兼容旧前端。
- `ts`（number，稳定字段）  
  - Unix 时间戳（秒，浮点）。
- `request_id`（string，稳定字段）  
  - 请求级 ID，用于串联 API/审计/WS。
- `trace_id`（string，稳定字段）  
  - 链路级 ID，默认可与 request_id 相同。
- `source`（string，扩展字段）  
  - 事件来源，如 `api.server`、`decision.executor`。
- `payload`（object，扩展字段）  
  - 业务内容。

---

## 2. 事件类型（当前）

### 2.1 action_started
触发时机：执行器开始执行动作。

payload 示例：

```json
{
  "action": {
    "name": "set_gain",
    "params": {"db": 2}
  }
}
```

### 2.2 action_retrying
触发时机：执行失败且仍有重试机会。

payload 示例：

```json
{
  "attempt": 1,
  "max_retries": 3,
  "error": "timeout"
}
```

### 2.3 action_failed
触发时机：执行失败且重试耗尽。

payload 示例：

```json
{
  "attempt": 3,
  "max_retries": 3,
  "error": "circuit_open"
}
```

### 2.4 action_executed
触发时机：动作执行成功。

payload 示例：

```json
{
  "action": {
    "name": "set_gain",
    "params": {"db": 2}
  },
  "attempts": 1
}
```

### 2.5 decision_circuit_open
触发时机：熔断器打开。

payload 示例：

```json
{
  "open_until": 1730000100.1,
  "failures": 5
}
```

### 2.6 upload_tune_started
触发时机：`/api/audio/tune` 开始处理上传音频（agent 模式）。

payload 示例：

```json
{
  "mode": "agent",
  "filename": "demo.wav",
  "max_steps": 6,
  "samplerate": 16000,
  "samples": 4800
}
```

### 2.7 upload_tune_step
触发时机：`/api/audio/tune` 每一轮迭代产生中间结果。

payload 示例：

```json
{
  "step": 2,
  "action": "adjust_gain",
  "fit": "warn",
  "error_db": 2.3,
  "combined_score": 3.14,
  "thought": "响度偏低，提升增益",
  "llm_used": true,
  "step_elapsed_ms": 220.4
}
```

Phase 2 / 2.5 扩展字段（可选）：

```json
{
  "error_code": "llm_parse_failed"
}
```

说明：

- `error_code` 仅在该步发生 LLM 回退或工具/参数校验异常时出现；
- 机器可读，便于前端与监控聚合；
- 常见取值：
  - `llm_missing_api_key`
  - `llm_http_error`
  - `llm_parse_failed`
  - `llm_exception`
  - `llm_invalid_tool_name`
  - `llm_invalid_tool_args`

### 2.8 upload_tune_completed
触发时机：`/api/audio/tune` 完成（包含正常完成与 fallback 结束）。

payload 示例：

```json
{
  "steps": 4,
  "fit": "good",
  "best_score": 1.28,
  "best_step": 3,
  "stop_reason": "fit_reached",
  "total_elapsed_ms": 1080.6
}
```

fallback 示例：

```json
{
  "steps": 0,
  "fit": "warn",
  "fallback": true,
  "fallback_reason": "agent 异常，已回退到 direct 模式: xxx"
}
```

---

## 3. 与 Phase 3 的关系

### 3.1 与 Phase 3-1（ContextAwarePolicy）的关系

- `ContextAwarePolicy`（cooldown / capabilities 过滤 / 冲突消解）属于**决策内部筛选逻辑升级**；
- 本阶段**未新增事件类型**，也**未改变事件 schema 主结构**；
- 因此 WebSocket/API 事件消费方无需做协议迁移。

### 3.2 与 Phase 3-3（history 语义统一）的关系

- Phase 3-3 将 `DecisionEngine` 的 `context.history` 统一为结构化记录（`timestamp/request_id/trace_id/status/latency_ms/action`）；
- 这属于**内部执行历史语义收敛**，用于与审计日志对齐；
- 本阶段同样**未新增事件类型**，也**未修改标准事件字段**；
- 因此现有事件消费者无需改造。

建议（后续可选增强）：

- 若需要更强可观测性，可新增可选事件（例如 `policy_filtered`）或在 `payload` 增补筛选统计字段（如 `filtered_by_cooldown_count`、`filtered_by_capability_count`），但不作为当前稳定契约要求。

---

## 4. 兼容策略

为兼容旧前端和旧事件处理逻辑，当前采用双写策略：

- `event_type`：新字段（标准）
- `type`：旧字段（兼容）

后续可在前端全面迁移后移除 `type`（需单独发布迁移计划）。

---

## 5. 稳定字段 vs 可扩展字段

### 稳定字段（建议作为契约断言）
- `event_type`
- `ts`
- `request_id`
- `trace_id`

### 可扩展字段
- `source`
- `payload` 内部子字段（不同 event_type 可不同）

---

## 6. 与审计日志/执行历史的映射建议

建议在审计日志和执行历史中至少保留：

- `request_id`
- `trace_id`
- `status`
- `action`
- `duration_ms`（或 history 中的 `latency_ms`）
- `error`（失败时）

从而实现 “API 返回 -> 审计 -> history -> WS 事件” 多链路按 request_id 对齐。

---

## 7. 统一错误结构（已落地）

API 返回中的错误建议统一为：

```json
{
  "ok": false,
  "error": {
    "code": "decision_not_available",
    "message": "decision not available"
  },
  "request_id": "req_xxx",
  "trace_id": "trace_xxx"
}
```

说明：

- `error.code`：机器可读，适合前端分支处理与告警聚合
- `error.message`：人类可读，便于排障
- `request_id/trace_id`：尽量回传，保证链路可追踪

已落地范围：

- `/api/decision/actions`
- `/api/decision/circuit`
- `/api/decision/audit`
- `/api/decision/execute`
- `/api/hardware/mic_profile`
- `/api/audio/tune`（顶层异常）

---

## 8. 后续计划

- 保持 WS 端到端一致性集成测试持续运行（request_id 贯通 API/审计/WS）
- 新增事件类型或 payload 字段时，先补文档再补契约测试
