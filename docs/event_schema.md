# Event Schema（Phase 1/Phase 2/Phase 2.5/Phase 3）

本文档定义统一事件结构，用于：

- WebSocket 广播（`/ws/agent`）
- 执行器 notifier 事件
- API 侧同步通知链路

目标：统一结构，保证可观测性与前后端消费一致性。

> 注：历史 `agent_messages.md` 中的事件说明已合并到本文件。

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
- `type`（string，兼容字段）  
- `ts`（number，稳定字段）  
- `request_id`（string，稳定字段）  
- `trace_id`（string，稳定字段）  
- `source`（string，扩展字段）  
- `payload`（object，扩展字段）

---

## 2. 事件类型（当前）

### 2.1 action_started
触发时机：执行器开始执行动作。

### 2.2 action_retrying
触发时机：执行失败且仍有重试机会。

### 2.3 action_failed
触发时机：执行失败且重试耗尽。

### 2.4 action_executed
触发时机：动作执行成功。

### 2.5 decision_circuit_open
触发时机：熔断器打开。

### 2.6 upload_tune_started
触发时机：`/api/audio/tune` 开始处理上传音频（agent 模式）。

### 2.7 upload_tune_step
触发时机：`/api/audio/tune` 每一轮迭代产生中间结果。

### 2.8 upload_tune_completed
触发时机：`/api/audio/tune` 完成（包含正常完成与 fallback 结束）。

### 2.9 ab_judge_started
触发时机：`/api/audio/ab_judge` 开始评测。

### 2.10 ab_judge_completed
触发时机：`/api/audio/ab_judge` 完成（成功或失败）。

---

## 3. 与 Phase 3 的关系

- `ContextAwarePolicy` 与 history 结构化属于内部治理演进；
- 不改变标准事件主结构；
- 消费端无需协议迁移。

---

## 4. 兼容策略

当前采用双写：

- `event_type`：新字段（标准）
- `type`：旧字段（兼容）

---

## 5. 稳定字段 vs 可扩展字段

### 稳定字段
- `event_type`
- `ts`
- `request_id`
- `trace_id`

### 可扩展字段
- `source`
- `payload` 内部子字段

---

## 6. 错误结构对齐

API 错误统一结构：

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

---

## 7. 后续计划

- 保持 WS 端到端一致性集成测试持续运行
- 新增事件或字段时，先补文档再补契约测试
