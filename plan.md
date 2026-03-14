# 项目迭代计划（Plan）

## 一、目标概述

本计划覆盖当前仓库从 Phase 1（可观测性与接口稳定）到 Phase 3（策略升级）的实施路径，目标是：

1. 保持线上行为稳定、可追踪；
2. 降低 `audio_tune` 单文件复杂度；
3. 为后续策略智能化与平台扩展建立可测试基础。

---

## 二、当前阶段结论

### Phase 1（可观测性与接口稳定）
状态：**已完成**

已落地项：

- 统一事件结构：`event_type / type / ts / request_id / trace_id / source / payload`
- 执行器事件统一与兼容双写（`event_type` + `type`）
- `/api/decision/execute` request_id/trace_id 贯通与回传
- `/api/audio/tune` request_id/trace_id 贯通与回传
- API 统一错误结构：`error.code / error.message`
- 审计字段稳定化（固定 key 集）
- WS 链路一致性与异常一致性测试（retry/timeout/circuit）已覆盖

---

## 三、Phase 2（进行中）：拆分 `audio_tune` Agent

状态：**进行中**

### 3.1 已完成拆分（P2-1 部分）

已拆分模块：

- `audio_agent/api/tune/contracts.py`
  - 风格常量与请求默认值
- `audio_agent/api/tune/profile_optimizer.py`
  - profile 默认值/归一化/应用/数值步进
- `audio_agent/api/tune/llm_adapter.py`
  - prompt 解析与 step 调参的 LLM 适配
- `audio_agent/api/tune/orchestrator.py`
  - 迭代流程编排（started/step/completed）

`audio_agent/api/audio_tune.py` 已完成接入，当前为“路由 + 组装 + fallback”。

### 3.2 待完成项（P2 收尾）

#### P2-2 路由进一步瘦身
- [ ] 将 `AGENT_TOOLS` 与 `_execute_tool` 下沉到 `audio_agent/api/tune/tools.py`
- [ ] 将 `_style_from_prompt` 下沉到 `contracts` 或 `prompt_parser` 模块
- [ ] `audio_tune.py` 仅保留：
  - 入参解析
  - orchestrator 调用
  - 音频输出打包
  - 顶层异常处理

#### P2-3 契约与异常治理
- [ ] 固化 `audio_tune` 响应契约文档（字段稳定/可扩展边界）
- [ ] 统一 LLM 失败原因 code（如 `llm_parse_failed`、`llm_http_error`）
- [ ] fallback reason 机器可读化（可用于前端条件渲染）

#### P2-4 测试补齐
- [ ] `llm_adapter` 单测：
  - fenced json
  - direct json
  - text kv
  - 非 json fallback
- [ ] `orchestrator` 单测：
  - fit good 提前结束
  - finish 工具提前结束
  - max_steps/min_step_ms 行为
- [ ] `profile_optimizer` 边界单测：
  - clamp 范围
  - soft compressor 不失真边界

---

## 四、Phase 3（待开始）：策略层升级

状态：**未开始**

### P3-1 新策略能力
- [ ] 新增 `ContextAwarePolicy`（保留 `SimplePolicy` 默认）
- [ ] cooldown 抑制重复动作
- [ ] capabilities 过滤不支持动作
- [ ] 冲突动作去重与裁决

### P3-2 灰度开关
- [ ] 在 app/factory 增加策略选择开关
- [ ] 环境变量灰度切换
- [ ] 默认仍走旧策略，确保回归风险可控

### P3-3 语义一致性
- [ ] 统一 history / audit / event 的时间与 request_id 语义
- [ ] 增加 latency_ms 等可观测字段（可选）

---

## 五、测试与CI计划

### 5.1 测试分层

1. 核心契约测试（必须）
   - `tests/test_decision_governance_api.py`
   - `tests/test_audio_tune_upload_api.py`
   - `tests/test_api_events_notify.py`
2. 链路一致性测试（必须）
   - `tests/test_ws_request_id_trace_integration.py`
   - `tests/test_phase1_exception_consistency.py`
3. 模块单测（Phase 2 补齐）
   - 新增 `tests/test_tune_llm_adapter.py`
   - 新增 `tests/test_tune_orchestrator.py`
   - 新增 `tests/test_tune_profile_optimizer.py`

### 5.2 执行命令建议

最小回归：

```bash
PYTHONPATH=$PWD pytest -q \
tests/test_api_events_notify.py \
tests/test_decision_governance_api.py \
tests/test_audio_tune_upload_api.py \
tests/test_ws_request_id_trace_integration.py \
tests/test_phase1_exception_consistency.py
```

全量：

```bash
PYTHONPATH=$PWD pytest -q
```

---

## 六、里程碑与验收

### M1（Phase 1）
状态：**完成**

- [x] 事件模型统一
- [x] request_id/trace_id 链路打通
- [x] 错误结构统一
- [x] 审计字段稳定化
- [x] WS 与异常一致性测试覆盖

### M2（Phase 2）
状态：**进行中**

验收标准：

- [ ] `audio_tune.py` 成为轻路由层
- [ ] llm/orchestrator/profile/tools 模块职责清晰
- [ ] 契约与回退行为保持兼容
- [ ] Phase 2 新增单测通过

### M3（Phase 3）
状态：**未开始**

验收标准：

- [ ] 新策略可灰度启用
- [ ] 默认行为与旧版兼容
- [ ] cooldown/capabilities/冲突裁决有效

---

## 七、风险与应对

1. 风险：拆分过程中字段变更导致前端兼容问题  
   应对：先保留旧字段，新增字段双写；用契约测试锁定关键结构。

2. 风险：LLM 适配逻辑拆分后回退路径失效  
   应对：为 `llm_adapter` 添加失败路径单测，并保留 numeric fallback。

3. 风险：策略层升级引起动作抖动  
   应对：灰度开关 + 回归对比 + 审计观测。

---

## 八、下一步执行清单（本周）

- [ ] 新建 `audio_agent/api/tune/tools.py` 并迁移工具路由
- [ ] 精简 `audio_agent/api/audio_tune.py` 到“路由编排壳”
- [ ] 新增 `tests/test_tune_llm_adapter.py`
- [ ] 新增 `tests/test_tune_orchestrator.py`
- [ ] 新增 `tests/test_tune_profile_optimizer.py`
- [ ] 更新 `docs/audio_tune.md` 的模块拆分说明与接口契约
