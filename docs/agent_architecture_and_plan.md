# Audio Agent 架构说明与改造计划（Plan）

本文档面向当前仓库代码现状，回答两个问题：

1. 这个项目的 Agent 架构是如何工作的？
2. 后续如果要工程化升级，应该按什么顺序改？

---

## 当前进度速览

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

### Phase 2（拆分 `audio_tune` Agent）

状态：**收尾中（P2-3 已完成）**

已完成拆分：`contracts / profile_optimizer / llm_adapter / orchestrator / tools / prompt_parser`，`audio_tune.py` 已精简为路由+组装+fallback。

异常治理（P2-3）已完成：LLM 失败机器可读错误码透传到 `actions` 与 WS step 事件。

待完成（P2-4 测试补齐）：

- [ ] `llm_adapter` 模块级单测（fenced json / direct json / text kv / 非 json fallback）
- [ ] `orchestrator` / `profile_optimizer` 边界单测（可选补强）

### Phase 3（策略层升级）

状态：**已完成（P3-1 / P3-2 / P3-3）**

已完成（P3-1）：

- 新增 `ContextAwarePolicy`（并保留 `SimplePolicy`）
- 实现 cooldown 检查（基于 `context.history`）
- 实现 capabilities 过滤（基于 `context.hw_info.mcp_capabilities`）
- 实现同名动作冲突消解（保留最高优先级）
- `audio_agent/decision/__init__.py` 已导出 `ContextAwarePolicy`

已完成（P3-2）：

- 在 `ApplicationFactory` 增加策略选择开关
- 支持环境变量切换 `SimplePolicy/ContextAwarePolicy`
- 支持策略参数环境变量：`DECISION_MAX_ACTIONS`、`DECISION_DEFAULT_COOLDOWN_SECONDS`
- 默认保持 `SimplePolicy`，实现灰度兼容

已完成（P3-3）：

- `DecisionEngine.process` 统一写入 history 结构化字段：
  - `timestamp`（标准时间字段）
  - `time`（兼容字段）
  - `request_id` / `trace_id`
  - `status`（`succeeded` / `failed`）
  - `latency_ms`
  - `action`
- 执行失败分支同样写入 history，保证成功/失败语义一致

### Phase 4（测试与回归护栏）

状态：**进行中（核心执行链路 + API 契约已补强）**

已完成：

- [x] decision 执行链路：幂等命中（`tests/test_decision_actions_executor_extra.py`）
- [x] decision 执行链路：熔断打开（`tests/test_decision_actions_executor_extra.py`）
- [x] decision 执行链路：重试边界（`tests/test_phase1_exception_consistency.py`）
- [x] decision 执行链路：熔断窗口结束后恢复（`tests/test_decision_circuit_recovery.py`）
- [x] API/审计一致性：request_id 贯通与异常一致性（现有 Phase1/Phase3/WS 集成测试）
- [x] API 契约稳定字段快照（`tests/test_phase4_api_contract_snapshot.py`）

待完成：

- [ ] `audio_tune` 集成：非 JSON 回退的更多边界断言（可选补强）

### Phase 2.5（调音 Agent 精度优化）

状态：**计划中**

---

## 1. 架构总览

当前项目可抽象为 5 层：

- API 编排层：`audio_agent/api/*`
- 应用装配层：`audio_agent/app/*`
- 决策层：`audio_agent/decision/*`
- 分析层：`audio_agent/analysis/*`
- 硬件抽象层：`audio_agent/hardware/*`

### 1.1 关键职责

- **analysis**：把原始音频转换成可决策指标（RMS/Peak/SNR/THD/Band/F0 等）。
- **decision**：基于规则与策略选动作，并交给执行器执行。
- **hardware**：统一抽象不同平台音频后端能力。
- **app**：装配依赖、生命周期管理、日志与探测信息汇总。
- **api**：对外暴露 HTTP/WebSocket，驱动调音 agent 流程并广播事件。

---

## 2. 关键模块拆解

## 2.1 决策层（核心 Agent 基座）

### 2.1.1 `Rule` / `RuleSet`

- `Rule.predicate(metrics)` 判定是否触发。
- 触发后可产出 `RuleResult`，包含：
  - `rule`
  - `action`
  - `priority`
  - `cooldown`
  - `meta`

### 2.1.2 `Policy`

- 当前默认 `SimplePolicy`：按 priority 排序并截断前 N 个动作。
- 已新增 `ContextAwarePolicy`：
  - cooldown 检查
  - capabilities 过滤
  - 同名动作冲突消解（最高优先级保留）
- 现阶段策略默认行为保持兼容（默认仍可使用 `SimplePolicy`）。

### 2.1.3 `ActionExecutor`

提供执行治理能力（这是当前架构亮点）：

- 幂等（idempotency cache + TTL）
- 重试（max_retries）
- 超时（timeout_ms）
- 熔断（连续失败阈值 + open window）
- 审计日志（audit deque）
- 执行事件通知（notifier）

这部分已经具备“生产级执行器”的雏形。

### 2.1.4 `DecisionEngine`

- 输入：metrics + context
- 流程：
  1. `rules.evaluate_results` 得候选
  2. `policy.select` 做筛选
  3. `executor.execute` 执行动作
- 同时可注入 `capabilities`，并写入 `hw_info["mcp_capabilities"]`。

---

## 2.2 API 中的“调音 Agent”（`audio_agent/api/audio_tune.py`）

它实现了一个“迭代式调优 Agent”：

1. 解析 prompt（关键词或 LLM）
2. 生成/更新 profile（增益、压缩、EQ）
3. 应用到音频并提取特征
4. 评估偏差（是否达标）
5. 决定继续迭代或停止

并且具备两层回退：

- LLM 失败 -> 数值策略 fallback
- Agent 主流程失败 -> direct 模式 fallback

这是“可用性优先”的正确思路。

---

## 2.3 应用装配层（`app`）

- `ApplicationFactory` 负责依赖构建：
  - 默认后端候选
  - 硬件能力探测
  - 决策引擎实例化
  - 策略构建与环境变量切换（P3-2 已接入）
- `Application` 负责：
  - start/stop 生命周期
  - probe 信息缓存
  - 日志缓冲与输出

---

## 2.4 硬件抽象层（`hardware`）

- 抽象接口：`AudioHardwareInterface`
- 多后端适配：
  - `sounddevice`（通用）
  - `coreaudio`（macOS）
  - `windows`
  - `linux`
  - `mock`
  - `miniaudio_virtual`（虚拟测试）

架构价值在于：上层无需关心平台差异。

---

## 3. 当前架构优点（结论）

1. 分层清晰，模块边界大体合理。
2. 执行治理能力齐全（幂等/重试/熔断/审计）。
3. API 层具备可靠回退路径，系统韧性较好。
4. 硬件能力探测与注入已经打通，便于 MCP/Agent 暴露能力。

---

## 4. 当前主要风险点（架构层）

1. `audio_tune.py` 单文件职责过重（编排 + LLM + 工具路由 + profile优化混在一起）。
2. policy 目前较“静态”，历史与能力约束利用仍可增强（P3 已完成首轮升级，后续可继续优化策略细粒度行为）。
3. 部分观测字段语义可继续统一（例如 history 与审计的字段映射仍可进一步标准化）。
4. API 与 decision 的事件模型还可进一步标准化（便于前端和日志系统消费）。

---

## 5. 后续改造计划（Plan）

以下计划遵循“先可观测、再解耦、后智能化”的顺序，避免一次性重构风险。

## Phase 0（本次）：文档与共识

目标：统一团队对当前架构与演进路线的认知。  
产出：

- 本文档（架构说明 + 改造计划）
- 评审确认改造优先级与里程碑

---

## Phase 1：可观测性与接口稳定（低风险，高收益）

### 目标

- 不改变核心行为，先提升可诊断性和一致性。

### 拟改项

1. 定义统一事件结构（event schema）：
   - `event_type`
   - `request_id`
   - `trace_id`
   - `ts`
   - `payload`
2. 统一 ActionExecutor 审计字段与 API 返回字段映射。
3. 为 `/api/decision/*` 和 `/api/audio/tune` 增加关联 id 透传。
4. 增加最小化文档：事件字典与错误码约定。

### 验收标准

- 能通过 request_id 串起一次完整调用链（API -> decision -> action -> ws event）。
- 错误场景可定位（限流、LLM 解析失败、熔断触发）。

### 实施清单（可直接转 Issue）

#### P1-1 统一事件模型

- [x] 在执行与广播链路统一字段：`event_type / ts / request_id / trace_id / source / payload`
- [x] `ActionExecutor._emit` 中历史 `type` 字段迁移为 `event_type`（兼容期双写）
- [x] `audio_agent/api/events.py` 在广播前补齐缺省字段（至少 `event_type`、`ts`）
- [x] `/api/audio/tune` 的 started/step/completed 事件改为统一结构

#### P1-2 链路 ID 贯通

- [x] `/api/decision/execute`：缺失 request_id 时自动生成并回传
- [x] `ActionExecutor.execute` 审计记录补 `trace_id`
- [x] `/api/audio/tune` 支持外部传入 request_id（可选）
- [x] WebSocket 广播事件始终包含 request_id

#### P1-3 审计字段标准化

- [x] 统一状态枚举：`started / succeeded / failed / rejected / deduplicated / retrying`
- [x] 统一错误结构：`error.code / error.message`（已在核心接口落地）
- [x] 审计项补充 `duration_ms`
- [x] `/api/decision/audit` 输出字段稳定化（已形成稳定字段白名单）

#### P1-4 文档与契约

- [x] 新增事件字典文档（字段定义、枚举、示例）
- [x] 新增错误码文档（`docs/error_codes.md`）
- [x] 标注稳定字段 vs 可扩展字段

### Phase 1 测试检查清单

- [x] 单测：ActionExecutor 事件字段完整性（间接覆盖于 notifier/broadcast 事件结构）
- [x] 单测：审计查询（status/action_name/request_id）过滤正确
- [x] API 测试：`/api/decision/execute` 返回 request_id
- [x] 集成测试：一次调用中 request_id 在 API 返回、审计、WS 事件中一致（新增 `tests/test_ws_request_id_trace_integration.py`）
- [x] 异常测试：circuit_open / timeout / retry 事件与审计一致（新增 `tests/test_phase1_exception_consistency.py`）

---

## Phase 2：拆分 `audio_tune` Agent（中风险，核心治理）

### 目标

- 将单文件重逻辑拆成可维护模块，降低回归风险。

### 拟拆分模块

- `audio_agent/api/tune/orchestrator.py`
- `audio_agent/api/tune/llm_adapter.py`
- `audio_agent/api/tune/profile_optimizer.py`
- `audio_agent/api/tune/tools.py`
- `audio_agent/api/tune/contracts.py`
- `audio_agent/api/tune/prompt_parser.py`

`audio_tune.py` 保留为轻路由层，仅做参数接收与响应拼装。

### 验收标准

- 现有接口协议保持兼容。
- 单测可覆盖：
  - LLM 成功 / 失败 fallback
  - finish 工具提前结束
  - max_steps 与 min_step_ms 行为

### 实施清单（可直接转 Issue）

#### P2-1 模块落地

- [x] 抽离 `contracts.py`：请求/响应结构、默认值、常量
- [x] 抽离 `llm_adapter.py`：LLM 调用、解析、重试、回退
- [x] 抽离 `tools.py`：工具注册与路由执行
- [x] 抽离 `profile_optimizer.py`：数值策略与 profile normalize
- [x] 抽离 `orchestrator.py`：迭代流程、停止条件、fallback 编排
- [x] 抽离 `prompt_parser.py`：关键词风格解析与空输入回退

#### P2-2 路由瘦身与兼容

- [x] `audio_tune.py` 仅保留 HTTP 参数解析与 orchestrator 调用
- [x] 保持返回字段兼容：`history/actions/tuning_profile/audio_base64`
- [x] 保持 direct fallback 行为不变

#### P2-3 异常治理

- [x] 统一 LLM 异常分类（HTTP/超时/解析失败/缺少 key/其他异常）
- [x] 统一 agent 失败回退原因文案（机器可读 + 人类可读）
- [x] 增强日志/事件字段（`error_code`）便于回归排查

### Phase 2 测试检查清单

- [~] 单测：LLM adapter 对 fenced JSON / direct JSON / text kv 的解析（当前主要由 `tests/test_audio_tune_upload_api.py` 间接覆盖，建议补模块级单测）
- [x] 单测：LLM 失败时 numeric fallback 生效
- [x] 单测：finish 工具触发提前停止
- [x] 单测：max_steps/min_step_ms 行为正确（集成路径已覆盖）
- [x] 契约测试：`/api/audio/tune` 返回字段与旧版本兼容
- [x] 回归测试：agent 异常后 direct fallback 不变
- [x] 单测：`prompt_parser` 关键词解析与空 prompt 回退（`tests/test_tune_prompt_parser.py`）

---

## Phase 2.5（新增）：调音 Agent 精度优化计划

状态：**计划中（建议紧接 Phase 2 收尾后执行）**

目标：在不破坏现有 API 契约的前提下，提升调音 Agent 的“达标率、稳定性、收敛速度”。

### 5.1 优化方向

#### P2.5-1 多目标评分函数（替代单一响度误差）

- [ ] 在 `orchestrator` 引入统一 score：
  - 响度误差（相对 `target_center_db`）
  - 动态范围误差（`dynamic_span_db`）
  - 频段误差（低频/存在感带）
  - 峰值安全惩罚（防 clipping）
- [ ] 支持按 `style_id` 定义权重（便于风格差异化）
- [ ] 保持返回 `evaluation.fit` 兼容，同时新增 `evaluation.score`

#### P2.5-2 自适应步长与振荡抑制

- [ ] 数值步进由固定步长改为误差驱动步长
- [ ] 检测振荡并自动缩步
- [ ] 对关键参数设置“单步最大改变量”

#### P2.5-3 最佳步回滚（best checkpoint）

- [ ] 每轮保存 `profile + score + features`
- [ ] 若连续 N 轮无提升，触发早停
- [ ] 最终输出历史最优 profile（而非最后一步）

#### P2.5-4 LLM 与数值层协同约束

- [ ] LLM 负责工具选择与方向
- [ ] 数值层负责硬约束（上下限、步长上限、平滑）
- [ ] 对 LLM 输出做统一 sanitize

#### P2.5-5 输入类型感知（可选增强）

- [ ] 对输入样本做轻量分类（speech/music/noise-heavy）
- [ ] 根据类型切换权重或初始 profile
- [ ] 输出中增加 `input_profile` 便于审计与复盘

#### P2.5-6 离线评测与回归护栏

- [ ] 建立最小评测集
- [ ] 新增回放评估脚本
- [ ] 将关键指标纳入 CI 门禁

---

## Phase 3：策略层升级（中高风险，能力增强）

### 目标

- 让 decision 层从“演示策略”演进到“上下文感知策略”。

### 拟改项

1. 新增 `ContextAwarePolicy`（可并存，逐步切换）：
   - 结合 `cooldown`
   - 结合 `history`
   - 结合 `hw_info.mcp_capabilities`
2. 动作冲突消解（例如同类动作去重/合并）。
3. 引入策略配置项（max_actions、cooldown_window 等）。

### 验收标准

- 同样输入下决策更稳定（减少抖动动作）。
- 不支持能力的动作不再入选。

### 实施清单（可直接转 Issue）

#### P3-1 新策略实现

- [x] 实现 `ContextAwarePolicy`（保留 `SimplePolicy` 作为默认）
- [x] 引入 cooldown 检查（基于 context.history）
- [x] 引入 capabilities 过滤（基于 `context.hw_info.mcp_capabilities`）
- [x] 动作冲突消解（同类动作去重、优先级裁决）

#### P3-2 配置化与灰度

- [x] 在 `ApplicationFactory` 增加策略选择开关
- [x] 支持按配置切换 `SimplePolicy/ContextAwarePolicy`
- [x] 提供灰度策略：默认旧策略，新策略按环境变量启用

#### P3-3 语义修正

- [x] 修正 `DecisionEngine.process` 中 history 的时间字段语义（记录 `timestamp`）
- [x] history entry 增加 `request_id/status/latency_ms`
- [x] 保持兼容字段 `time`，并保证失败分支也记录 history

### Phase 3 测试检查清单

- [x] 单测：cooldown 生效，短时间重复动作被抑制（`tests/test_context_aware_policy.py`）
- [x] 单测：capabilities 不支持的动作被过滤（`tests/test_context_aware_policy.py`）
- [x] 单测：冲突动作只保留最终动作（`tests/test_context_aware_policy.py`）
- [x] 回归：默认配置下行为与旧版一致（默认策略未切换）
- [x] 灰度：策略切换能力与工厂配置测试已覆盖（`tests/test_application_factory_policy_switch.py`）
- [x] history 结构化语义测试已覆盖（`tests/test_decision_engine_history_semantics.py`）

---

## Phase 4：测试与回归护栏（持续进行）

### 目标

- 给演进建立安全网。

### 拟改项

1. decision 执行链路测试增强：
   - 幂等命中
   - 熔断打开/恢复
   - 重试边界
2. audio_tune agent 集成测试：
   - prompt 解析路径
   - LLM 文本非 JSON 回退
   - direct fallback
3. API 契约测试（关键字段稳定性）。

### 验收标准

- 核心路径测试通过率稳定。
- 重构后接口与行为不回退。

### Phase 4 测试检查清单（当前进度）

- [x] 幂等命中：`tests/test_decision_actions_executor_extra.py::test_executor_idempotency_deduplicates_and_audit_status`
- [x] 熔断打开：`tests/test_decision_actions_executor_extra.py::test_executor_circuit_open_rejects`
- [x] 重试边界：`tests/test_phase1_exception_consistency.py::test_phase1_retry_event_payload_and_audit_attempts_consistent_without_ws`
- [x] 熔断恢复：`tests/test_decision_circuit_recovery.py::test_executor_circuit_recovery_after_open_window`
- [x] request_id/trace_id 一致性：`tests/test_ws_request_id_trace_integration.py`
- [x] API 契约字段快照：`tests/test_phase4_api_contract_snapshot.py`
- [ ] audio_tune 非 JSON 回退补强（可选）

---

## 6. 建议执行顺序与人天预估（可按团队规模调整）

- Phase 1：2~4 人天
- Phase 2：4~8 人天
- Phase 2.5：3~6 人天
- Phase 3：3~6 人天
- Phase 4：持续并行（每阶段至少 30% 时间投入测试）

---

## 7. 里程碑与验收门禁（建议）

### M1（完成 Phase 1）

- [x] 事件模型统一
- [x] request_id 链路打通
- [x] 审计字段基础稳定（request_id/trace_id/duration_ms）
- [x] 统一错误结构核心落地（error.code/error.message）
- [x] WS 端到端一致性集成测试通过（基础链路）
- [x] 异常场景一致性测试通过（retry/timeout/circuit）

### M2（完成 Phase 2）

- [x] `audio_tune.py` 完成模块化拆分并完成异常治理
- [x] API 契约兼容通过
- [x] LLM 回退链路稳定
- [~] `llm_adapter` 模块级单测待补齐

### M2.5（完成 Phase 2.5）

- [ ] 多目标评分上线并可配置权重
- [ ] 最佳步回滚与早停机制上线
- [ ] 自适应步长机制上线并通过回归
- [ ] 精度指标达到 5.3 的量化门槛

### M3（完成 Phase 3）

- [x] ContextAwarePolicy 已实现并完成策略开关接入
- [x] 能力过滤和 cooldown 逻辑已落地
- [x] 默认策略回归通过（默认仍为 SimplePolicy）
- [x] 策略灰度与配置化切换完成（环境变量切换）
- [x] history 语义统一（P3-3）完成并有测试覆盖
- [x] Phase 3 策略测试清单补齐（cooldown/capabilities/冲突消解）

### M4（持续 Phase 4）

- [~] 回归护栏常态化（核心执行链路与 API 契约已补强，仍需 tune 非 JSON 边界补强）
- [ ] 发布前执行全量测试
- [ ] 故障可追踪、可复现、可定位

---

## 8. 本文档对应当前“是否立即改代码”的结论

结论：**Phase 1 已完成；Phase 2-3（异常治理）已完成，Phase 2 进入最终收尾（主要剩余 llm_adapter 模块级单测）；Phase 3（P3-1/2/3）与对应核心测试已完成；Phase 4 已完成核心执行链路测试增强与 API 契约护栏，进入持续补强阶段。**  
下一步建议：优先补齐 Phase 2 的 adapter 模块测试，再补 Phase 4 的 tune 非 JSON 边界断言。  
原因：当前主链路稳定性已显著提升，剩余工作集中在测试覆盖面的“边界与契约”层面。
