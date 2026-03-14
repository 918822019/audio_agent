# 音频调优 API（/api/audio/tune）

## 1. 接口概览

- 路由：`POST /api/audio/tune`
- Content-Type：`multipart/form-data`
- 核心输入：`file`（音频文件）
- 支持格式：wav/mp3/flac（由 `soundfile` + 现有解码链路决定）
- 返回：JSON（包含调优历史、动作轨迹、最终参数、Base64 音频）

> 当前端点固定走 `agent` 迭代流程。即使传 `mode=direct`，也会先尝试 agent，失败再回退 direct。

---

## 2. 请求参数

表单字段（`multipart/form-data`）：

- `file`：上传音频文件（必填）
- `mode`：默认 `agent`（传 `direct` 会被覆盖为 `agent`）
- `max_steps`：最大迭代步数，默认 `5`
- `min_step_ms`：每步最小时长（ms），默认 `120`
- `prompt`：风格提示词（可空）
- `use_llm`：是否启用 LLM（`true/false`）
- `llm_api_key`：请求级 API Key（可选，优先于环境变量）
- `request_id`：请求链路 ID（可选，不传则后端生成）
- `trace_id`：追踪 ID（可选，不传默认等于 request_id）

---

## 3. 返回结构（稳定字段）

成功时：

- `ok`：`true`
- `request_id` / `trace_id`
- `mode`：`agent` 或回退后的 `direct`
- `history`：每轮特征与评估
- `actions`：每轮动作轨迹
- `tuning_profile`：最终调优参数
- `features`：最终特征
- `evaluation`：最终评估
- `audio_base64`：调优后 wav 数据（Base64）

错误时（顶层异常）：

```json
{
  "ok": false,
  "error": {
    "code": "audio_tune_failed",
    "message": "..."
  },
  "request_id": "...",
  "trace_id": "..."
}
```

---

## 4. Phase 2 模块拆分现状

当前 `audio_tune` 已完成主体拆分：

- `audio_agent/api/tune/contracts.py`
  - 风格常量、目标响度中心等契约定义
- `audio_agent/api/tune/prompt_parser.py`
  - 关键词风格解析与 fallback
- `audio_agent/api/tune/tools.py`
  - 工具定义（`AGENT_TOOLS`）与工具执行
- `audio_agent/api/tune/profile_optimizer.py`
  - profile 默认值/归一化/应用/数值步进
- `audio_agent/api/tune/llm_adapter.py`
  - LLM 调用、解析、多格式兜底、错误分类
- `audio_agent/api/tune/orchestrator.py`
  - 迭代编排、停止条件、事件发射

`audio_agent/api/audio_tune.py` 目前主要承担：

1. HTTP 入参解析  
2. orchestrator 调用  
3. 输出打包（文件写回 + Base64）  
4. 顶层 direct fallback 与错误返回

---

## 5. Phase 2-3（异常治理）当前落地点

### 5.1 LLM 异常分类（机器可读）

`llm_adapter.llm_step_agent_profile` 已输出 `error_code`（在 fallback 分支）：

- `llm_missing_api_key`
- `llm_http_error`
- `llm_parse_failed`
- `llm_exception`

这些字段已透传到：

- `actions[*].error_code`
- `upload_tune_step` 事件 payload 的 `error_code`

### 5.2 回退原因文案（人类可读 + 机器可读并存）

- 人类可读：`thought` 保留详细原因与返回预览文本
- 机器可读：`error_code` 用于前端条件渲染、告警聚合、测试断言

### 5.3 错误结构统一

端点顶层异常统一为：

- `error.code`
- `error.message`

与 `/api/decision/*` 保持一致。

---

## 6. 事件说明（与 WS 联动）

该接口会通过 `api_events.notify` 广播标准事件：

- `upload_tune_started`
- `upload_tune_step`
- `upload_tune_completed`

每个事件均含：

- `event_type/type`
- `request_id/trace_id`
- `ts`
- `source`
- `payload`

其中 step 事件 payload 可包含：

- `step`
- `action`
- `fit`
- `error_db`
- `thought`
- `llm_used`
- `step_elapsed_ms`
- `error_code`（当 LLM fallback 时出现）

---

## 7. 前端接入建议

前端建议优先读取：

1. `actions[].error_code`（机器分支）
2. `history[].thought`（人类说明）
3. `evaluation.fit`（最终状态）

典型策略：

- 若 `error_code in {"llm_http_error","llm_parse_failed","llm_exception"}`：
  - 显示“已自动回退数值调参”
- 若 `error_code == "llm_missing_api_key"`：
  - 提示补充 API Key（可继续运行）

---

## 8. 本地测试

启动服务：

```bash
uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
```

运行核心回归：

```bash
PYTHONPATH=$PWD pytest -q \
tests/test_audio_tune_upload_api.py \
tests/test_ws_request_id_trace_integration.py
```

---

## 9. 后续建议（Phase 2 收尾）

- 增加 `llm_adapter` 模块级单测（HTTP/解析/限流重试）
- 将 `error_code` 在 `docs/error_codes.md` 的 tune 小节保持同步
- 保持事件 payload 的向后兼容（新增字段不破坏既有消费方）
