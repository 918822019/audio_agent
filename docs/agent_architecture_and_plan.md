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

状态：**未开始**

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
- 优点：简单稳定。
- 局限：尚未充分利用 cooldown/history/capabilities。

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
2. policy 目前较“静态”，历史与能力约束利用不充分。
3. 部分观测字段语义可继续统一（例如决策历史的时间字段可结构化）。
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

### Phase 1 当前进度说明（已更新）

#### 已完成（代码侧）

1. **事件标准化落地（events 广播层）**
   - `audio_agent/api/events.py` 增加归一化逻辑。
   - 对任意事件补齐 `event_type/ts/request_id/trace_id/source/payload`。
   - 保留 `type` 字段用于前端兼容。

2. **执行器事件标准化**
   - `ActionExecutor._emit` 统一输出标准字段。
   - 熔断/重试/失败/成功事件均带上 request_id、trace_id。
   - 审计日志新增 `trace_id` 与 `duration_ms`。

3. **决策执行 API 链路 ID 贯通**
   - `/api/decision/execute` 缺失 `request_id` 自动生成。
   - 响应体回传 `request_id` 与 `trace_id`。
   - 批量执行默认继承同一请求级 request_id（可被子项覆盖）。

4. **调音接口链路 ID 贯通**
   - `/api/audio/tune` 支持外部传入 `request_id/trace_id`。
   - 响应体回传 `request_id/trace_id`。
   - 调音流程关键事件（started/step/completed）按统一 schema 广播。

5. **参数健壮性修复**
   - 修复 `ActionExecutor.execute()` 在 `timeout_ms/max_retries=None` 时 `int(None)` 异常问题，确保接口在省略参数时稳定执行。

6. **统一错误结构落地（收尾）**
   - `/api/decision/*` 核心接口与 `/api/audio/tune` 顶层异常返回统一为 `error.code/error.message`。
   - `/api/decision/audit` 返回字段稳定化，便于前端和测试断言。

#### 已完成（测试侧）

1. 新增并增强 `tests/test_api_events_notify.py`
   - 覆盖 legacy `type` 事件归一化到标准字段。
   - 覆盖显式标准字段保留行为。
2. 增强 `tests/test_audio_tune_upload_api.py`
   - 覆盖 `/api/audio/tune` 的 `request_id/trace_id` 透传断言。
   - 覆盖 `history/actions` step 一致性与关键字段类型断言。
   - 覆盖 LLM 多格式输出解析与失败回退路径。
3. 增强 `tests/test_decision_governance_api.py`
   - 覆盖单动作/批量执行的 request_id、trace_id 回传。
   - 覆盖审计日志 request_id/trace_id 一致性。
   - 覆盖幂等去重（`deduplicated`）审计状态断言。
   - 覆盖错误结构稳定断言与审计字段白名单断言。
4. 新增 `tests/test_ws_request_id_trace_integration.py`
   - 断言同一 request_id/trace_id 在 API 返回与 WS 事件中一致（decision 与 audio_tune 两条链路）。
5. 新增 `tests/test_phase1_exception_consistency.py`
   - 覆盖超时重试场景下 `action_retrying/action_failed` 事件与审计 `failed` 对齐。
   - 覆盖熔断开启场景下 `decision_circuit_open` 事件与后续 `rejected` 审计对齐。
   - 覆盖重试次数与事件 payload `attempt/max_retries` 的一致性断言。

#### 尚未完成（Phase 1 收尾）

1. 无阻塞项，Phase 1 已完成；建议进入 Phase 2（拆分 `audio_tune`）。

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

### Phase 2 当前进度说明（已更新）

#### 已完成（代码侧）

1. **工具层独立**
   - 新增 `audio_agent/api/tune/tools.py`。
   - 将 `AGENT_TOOLS` 与工具执行逻辑从 `audio_tune.py` 拆出。
   - `audio_tune.py` / `llm_adapter` 通过注入方式复用工具定义与执行函数。

2. **Prompt 解析层独立**
   - 新增 `audio_agent/api/tune/prompt_parser.py`。
   - 将 `_style_from_prompt` 逻辑下沉，统一关键词匹配与 fallback 行为。
   - `audio_tune.py` 改为调用 `prompt_parser.style_from_prompt`。

3. **路由层进一步瘦身**
   - `audio_tune.py` 保留路由、参数解析、编排调用与结果组装。
   - 迭代执行主流程由 `orchestrator.run_agent_tuning` 负责。

4. **异常治理（Phase 2-3）完成**
   - `llm_adapter` 统一输出机器可读错误码：
     - `llm_missing_api_key`
     - `llm_http_error`
     - `llm_parse_failed`
     - `llm_exception`
   - `orchestrator` 透传 `error_code` 到：
     - `actions[*].error_code`
     - `upload_tune_step` 事件 `payload.error_code`
   - 人类可读原因继续保留在 `history[*].thought`，确保可排障。

#### 已完成（测试侧）

1. 新增 `tests/test_tune_prompt_parser.py`
   - 覆盖空 prompt fallback（`empty_prompt_fallback`）。
   - 覆盖关键词命中（`radio_host`）。
   - 覆盖无关键词回退/弱匹配兼容断言。
2. 既有 `tests/test_audio_tune_upload_api.py` 已覆盖 LLM 失败回退、旧格式兼容、工具 stop 行为等关键路径。

#### 尚未完成（Phase 2 收尾）

1. `llm_adapter` 模块级单测仍待补齐（当前以接口集成为主）。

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

收益：

- 降低“响度达标但听感失真/发闷/刺耳”的误判；
- 使调优目标更接近真实听感和业务要求。

#### P2.5-2 自适应步长与振荡抑制

- [ ] 数值步进由固定步长改为误差驱动步长：
  - 误差大 -> 步长大
  - 误差小 -> 步长小
- [ ] 检测误差符号反复翻转（振荡）时自动缩步
- [ ] 对关键参数设置“单步最大改变量”

收益：

- 提升收敛速度；
- 减少来回抖动导致的过调和听感不稳定。

#### P2.5-3 最佳步回滚（best checkpoint）

- [ ] 每轮保存 `profile + score + features`
- [ ] 若连续 N 轮无提升，触发早停
- [ ] 最终输出历史最优 profile（而非最后一步）

收益：

- 显著降低“最后一步变差”风险；
- 在有限步数下提升最终质量稳定性。

#### P2.5-4 LLM 与数值层协同约束

- [ ] LLM 负责工具选择与方向（tool routing）
- [ ] 数值层负责硬约束（上下限、步长上限、平滑）
- [ ] 对 LLM 输出进行统一 sanitize（非法字段/越界值兜底）

收益：

- 保留 LLM 的语义优势；
- 避免 LLM 直接输出导致的参数跳变和不稳定。

#### P2.5-5 输入类型感知（可选增强）

- [ ] 对输入样本做轻量分类（speech/music/noise-heavy）
- [ ] 根据类型切换权重或初始 profile
- [ ] 输出中增加 `input_profile` 便于审计与复盘

收益：

- 同一风格在不同输入条件下更稳健；
- 减少“同 prompt、不同素材效果差异过大”的问题。

#### P2.5-6 离线评测与回归护栏

- [ ] 建立最小评测集（多风格、多响度、多噪声）
- [ ] 新增回放评估脚本（统一输出 score/fit/steps）
- [ ] 将关键指标纳入 CI 门禁（不低于基线）

收益：

- 让“精度提升”可量化、可回归、可对比；
- 避免主观听感驱动导致的不可控回退。

### 5.2 建议实施顺序

1. P2.5-1 多目标评分
2. P2.5-3 最佳步回滚
3. P2.5-2 自适应步长与振荡抑制
4. P2.5-4 LLM 协同约束
5. P2.5-5 输入类型感知（可选）
6. P2.5-6 离线评测与 CI 护栏

### 5.3 验收标准（量化）

- [ ] 在固定评测集上，`fit=good` 比例较基线提升 ≥ 10%
- [ ] 平均迭代步数不增加或下降（目标：≤ 基线 + 0.3 步）
- [ ] 过调/振荡样本比例下降 ≥ 30%
- [ ] 无 API 契约破坏（`history/actions/evaluation/tuning_profile/audio_base64` 保持兼容）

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

- [ ] 实现 `ContextAwarePolicy`（保留 `SimplePolicy` 作为默认）
- [ ] 引入 cooldown 检查（基于 context.history）
- [ ] 引入 capabilities 过滤（基于 `context.hw_info.mcp_capabilities`）
- [ ] 动作冲突消解（同类动作去重、优先级裁决）

#### P3-2 配置化与灰度

- [ ] 在 `ApplicationFactory` 增加策略选择开关
- [ ] 支持按配置切换 `SimplePolicy/ContextAwarePolicy`
- [ ] 提供灰度策略：默认旧策略，新策略按环境变量启用

#### P3-3 语义修正

- [ ] 修正 `DecisionEngine.process` 中 history 的时间字段语义（记录 timestamp）
- [ ] history entry 增加 request_id/status/latency_ms（可选）
- [ ] 保证审计、事件、history 三处语义一致

### Phase 3 测试检查清单

- [ ] 单测：cooldown 生效，短时间重复动作被抑制
- [ ] 单测：capabilities 不支持的动作被过滤
- [ ] 单测：冲突动作只保留最终动作
- [ ] 回归：默认配置下行为与旧版一致
- [ ] 灰度：切换策略后输出稳定、无异常放大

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

### 实施清单（可直接转 Issue）

#### P4-1 决策链路护栏

- [ ] 幂等命中测试（deduplicated）
- [ ] 熔断开启/恢复测试
- [ ] 超时与重试边界测试
- [ ] 审计查询过滤与分页测试

#### P4-2 调音链路护栏

- [ ] prompt 解析多分支测试（关键词/LLM）
- [ ] LLM 非 JSON 回退测试
- [ ] agent 异常 -> direct fallback 测试
- [ ] action/history 结构稳定性测试

#### P4-3 API 契约与非功能

- [ ] `/api/decision/*` 契约字段稳定测试
- [ ] `/api/audio/tune` 契约字段稳定测试
- [ ] 关键路径耗时基线（性能回归监控）
- [ ] 异常注入（429、网络抖动、timeout）韧性测试

### Phase 4 测试检查清单

- [ ] 每次改动触发最小回归套件
- [ ] 每个阶段结束前执行全量回归
- [ ] 回归失败必须给出根因与修复链接
- [ ] 保持测试覆盖率不下降（关键模块建议逐步提升）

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

- [ ] ContextAwarePolicy 可灰度启用
- [ ] 能力过滤和 cooldown 生效
- [ ] 默认策略回归通过

### M4（持续 Phase 4）

- [ ] 回归护栏常态化
- [ ] 发布前执行全量测试
- [ ] 故障可追踪、可复现、可定位

---

## 8. 本文档对应当前“是否立即改代码”的结论

结论：**Phase 1 已完成；Phase 2-3（异常治理）已完成，Phase 2 进入最终收尾（主要剩余 llm_adapter 模块级单测）；可并行启动 Phase 2.5 设计与基线评测准备。**  
原因：工具、prompt 解析、orchestrator、llm/profile/contracts 已完成模块化拆分，且 `error_code` 已在 actions 与 WS step 事件透传；当前剩余工作主要是测试颗粒度提升，不影响进入下一阶段方案设计。
