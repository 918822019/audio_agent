# Event Schema（Phase 1）

本文档定义 Phase 1 引入的统一事件结构，用于：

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

---

## 3. 兼容策略

为兼容旧前端和旧事件处理逻辑，当前采用双写策略：

- `event_type`：新字段（标准）
- `type`：旧字段（兼容）

后续可在前端全面迁移后移除 `type`（需单独发布迁移计划）。

---

## 4. 稳定字段 vs 可扩展字段

### 稳定字段（建议作为契约断言）
- `event_type`
- `ts`
- `request_id`
- `trace_id`

### 可扩展字段
- `source`
- `payload` 内部子字段（不同 event_type 可不同）

---

## 5. 与审计日志的映射建议

建议在审计日志中至少保留：

- `request_id`
- `trace_id`
- `status`
- `action`
- `duration_ms`
- `error`（失败时）

从而实现 “API 返回 -> 审计 -> WS 事件” 三链路按 request_id 关联。

---

## 6. 后续计划（Phase 1 未完成项）

- 为 `/api/audio/tune` 全流程事件接入统一 schema
- 定义统一错误对象结构（`error.code` / `error.message`）
- 增加契约测试，校验 WS 事件字段完整性
