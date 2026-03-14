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

顶层新增字段（Phase 2.5-1 / 2.5-3）：

- `best_score`：全流程最优综合评分（越低越好）
- `best_step`：达到最优评分的步号
- `stop_reason`：停止原因（如 `fit_reached`、`early_stop_no_improve`、`early_stop_good_stable`、`llm_finish`、`profile_limit_reached`）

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

## 5. Phase 2.5 关键能力落地（当前）

### 5.1 Phase 2.5-1：多目标综合评分（已落地）

在 `orchestrator` 中引入 `combined_score`（越低越好），并贯穿：

- 每步 `history[*].combined_score`
- 每步 `actions[*].combined_score`
- 结果 `best_score`、`best_step`

主惩罚项：

- 响度误差项
- 动态范围惩罚项（过大时）
- 峰值惩罚项（接近/超过 0dBFS 风险）

### 5.2 Phase 2.5-2：自适应步长与振荡抑制（已落地）

在 `profile_optimizer.step_agent_profile` 中实现：

- 按误差区间动态缩放步长
- 小误差场景自动缩步
- 基于历史检测 gain 方向振荡并抑制（缩步）

### 5.3 Phase 2.5-3：最佳步回滚与早停（已落地）

在 `orchestrator` 中实现：

- 连续无改进早停：`early_stop_no_improve`
- 达标且稳定波动早停：`early_stop_good_stable`
- 结束时 `rollback_to_best`，输出最佳 checkpoint 对应 profile

### 5.4 Phase 2.5-4：LLM 与数值层协同约束（已落地）

在 `tools.py` + `llm_adapter.py` 中实现：

- 工具名校验：非法工具名回退数值调参（`llm_invalid_tool_name`）
- 参数键白名单过滤：非法参数键剔除（`llm_invalid_tool_args`）
- 参数最终归一化：统一走 `normalize_agent_profile`

---

## 6. LLM 异常治理（机器可读）

`llm_adapter.llm_step_agent_profile` 已输出 `error_code`，并透传到：

- `actions[*].error_code`
- `upload_tune_step` 事件 payload 的 `error_code`

常见值：

- `llm_missing_api_key`
- `llm_http_error`
- `llm_parse_failed`
- `llm_exception`
- `llm_invalid_tool_name`
- `llm_invalid_tool_args`

---

## 7. 事件说明（与 WS 联动）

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

其中 `upload_tune_step` payload 常见字段：

- `step`
- `action`
- `fit`
- `error_db`
- `combined_score`
- `thought`
- `llm_used`
- `step_elapsed_ms`
- `error_code`（LLM fallback 或参数校验异常时出现）

`upload_tune_completed` payload 常见字段：

- `steps`
- `fit`
- `best_score`
- `best_step`
- `stop_reason`
- `total_elapsed_ms`

---

## 8. 前端接入建议

前端建议优先读取：

1. `evaluation.fit`（最终状态）
2. `best_score` / `best_step`（全局最优表现）
3. `stop_reason`（停止语义）
4. `actions[].error_code`（机器分支）
5. `history[].thought`（人类说明）

典型策略：

- 若 `error_code in {"llm_http_error","llm_parse_failed","llm_exception"}`：
  - 显示“已自动回退数值调参”
- 若 `error_code == "llm_missing_api_key"`：
  - 提示补充 API Key（可继续运行）
- 若 `stop_reason in {"early_stop_no_improve","early_stop_good_stable"}`：
  - 提示“已提前停止并选择最佳步结果”

---

## 9. 本地测试

启动服务：

```bash
uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
```

运行核心回归：

```bash
PYTHONPATH=$PWD pytest -q \
tests/test_audio_tune_upload_api.py \
tests/test_tune_orchestrator.py \
tests/test_tune_llm_adapter.py
```
