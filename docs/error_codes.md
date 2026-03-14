# Error Codes（Phase 1/Phase 2/Phase 2.5）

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

## 2.3 audio_tune 相关（顶层）

- `audio_tune_failed`
  - 场景：音频调优接口顶层异常

## 2.4 audio_tune 相关（迭代内机器可读错误码）

> 以下错误码当前不在顶层 `error.code` 中返回，而是出现在调优迭代结果中：
>
> - `actions[*].error_code`
> - `upload_tune_step` 事件 `payload.error_code`

- `llm_missing_api_key`
  - 场景：未提供请求级 key 且环境无可用 key，自动回退数值调参
- `llm_http_error`
  - 场景：LLM HTTP 调用失败（包含限流重试后失败），自动回退数值调参
- `llm_parse_failed`
  - 场景：LLM 返回内容无法解析为可执行参数，自动回退数值调参
- `llm_exception`
  - 场景：LLM 调用其他异常，自动回退数值调参
- `llm_invalid_tool_name`
  - 场景：LLM 返回非法工具名，触发工具名校验后回退数值调参
- `llm_invalid_tool_args`
  - 场景：LLM 返回包含非法参数键，触发参数白名单过滤（非法键被剔除）

---

## 3. 执行器内部错误（用于 message / 审计）

以下字符串目前主要出现在执行器抛错 message 或审计中，不一定都包裹为 `error.code`：

- `circuit_open`
- `action_execute_failed`
- `action timeout: ...`

建议后续进一步统一为结构化错误对象。

---

## 4. 前端处理建议

- 优先按 `error.code` 分支，不要依赖 `message` 文案
- 对 `/api/audio/tune`，同时关注 `actions[].error_code`（迭代级机器可读状态）
- 未识别 code 时走通用错误提示
- 记录 `request_id` 便于与后端审计/WS 事件对齐

---

## 5. 版本约定

- 本文档对应 Phase 1 完成 + Phase 2.5-4 完成版本
- 新增错误码时，需同步更新：
  1) 本文档  
  2) 接口契约测试（至少 1 条）
