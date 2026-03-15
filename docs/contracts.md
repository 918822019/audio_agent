# 契约文档（事件与错误码）

本文档合并了 `events.md`（事件与消息）和 `error_codes.md`（错误码），作为前后端、事件与错误处理的权威契约来源。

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

稳定字段：`event_type`、`ts`、`request_id`、`trace_id`。兼容字段 `type` 保留以兼容历史客户端。

---

## 2. 事件类型（当前）

- `action_started`
- `action_retrying`
- `action_failed`
- `action_executed`
- `decision_circuit_open`
- `upload_tune_started`
- `upload_tune_step`
- `upload_tune_completed`
- `ab_judge_started`
- `ab_judge_completed`

事件 payload 为可扩展字段，但必须包含 `request_id/trace_id/ts/source`。

---

## 3. 统一错误结构

错误返回统一格式：

```json
{
  "ok": false,
  "error": { "code": "decision_not_available", "message": "..." },
  "request_id": "req_xxx",
  "trace_id": "trace_xxx"
}
```

`error.code` 为枚举字段，用于前端与监控分支处理；`message` 为人类可读描述。

---

## 4. 已落地错误码（示例）

- `decision_not_available`
- `executor_not_available`
- `decision_actions_failed`
- `circuit_state_not_available`
- `decision_circuit_failed`
- `audit_not_available`
- `decision_audit_failed`
- `invalid_action_item`
- `action_execute_failed`
- `decision_execute_failed`
- `mic_profile_apply_failed`
- `audio_tune_failed`

迭代内错误码（在 `actions[*].error_code` 或 `upload_tune_step.payload.error_code`）：

- `llm_missing_api_key`
- `llm_http_error`
- `llm_parse_failed`
- `llm_exception`
- `llm_invalid_tool_name`
- `llm_invalid_tool_args`

---

## 5. 建议与治理

- 新增事件或错误码前请先补充文档并写契约测试。
- 客户端优先按 `event_type` 和 `error.code` 分支处理。
