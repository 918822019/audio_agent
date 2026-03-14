# Error Codes（Phase 1 收尾）

本文档定义 API 统一错误结构中的 `error.code` 枚举，便于：

- 前端稳定分支处理
- 监控与告警聚合
- 联调与排障

---

## 1. 统一错误结构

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

字段说明：

- `error.code`：机器可读、可枚举
- `error.message`：人类可读
- `request_id` / `trace_id`：链路追踪

---

## 2. 已落地错误码（当前代码）

## 2.1 decision 相关

- `decision_not_available`
  - 场景：决策引擎不存在
- `executor_not_available`
  - 场景：执行器不存在
- `decision_actions_failed`
  - 场景：查询动作历史异常
- `circuit_state_not_available`
  - 场景：熔断状态接口不可用
- `decision_circuit_failed`
  - 场景：查询熔断状态异常
- `audit_not_available`
  - 场景：审计接口不可用
- `decision_audit_failed`
  - 场景：查询审计异常
- `invalid_action_item`
  - 场景：批量执行时 item 非对象
- `action_execute_failed`
  - 场景：批量某条动作执行失败
- `decision_execute_failed`
  - 场景：执行入口发生未分类异常

## 2.2 hardware 相关

- `mic_profile_apply_failed`
  - 场景：应用麦克风配置失败

## 2.3 audio_tune 相关

- `audio_tune_failed`
  - 场景：音频调优接口顶层异常

---

## 3. 执行器内部错误（用于 message / 审计）

以下字符串目前主要出现在执行器抛错 message 或审计中，不一定都包裹为 `error.code`：

- `circuit_open`
- `action_execute_failed`
- `action timeout: ...`

建议后续（Phase 2）进一步统一为结构化错误对象。

---

## 4. 前端处理建议

- 优先按 `error.code` 分支，不要依赖 `message` 文案
- 未识别 code 时走通用错误提示
- 记录 `request_id` 便于与后端审计/WS 事件对齐

---

## 5. 版本约定

- 本文档对应 Phase 1 收尾版本
- 新增错误码时，需同步更新：
  1) 本文档  
  2) 接口契约测试（至少 1 条）
