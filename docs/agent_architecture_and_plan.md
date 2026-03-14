# Audio Agent 架构说明与改造计划（Plan）

本文档面向当前仓库代码现状，回答两个问题：

1. 这个项目的 Agent 架构是如何工作的？
2. 后续如果要工程化升级，应该按什么顺序改？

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

`audio_tune.py` 保留为轻路由层，仅做参数接收与响应拼装。

### 验收标准
- 现有接口协议保持兼容。
- 单测可覆盖：
  - LLM 成功 / 失败 fallback
  - finish 工具提前结束
  - max_steps 与 min_step_ms 行为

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

---

## 6. 建议执行顺序与人天预估（可按团队规模调整）

- Phase 1：2~4 人天
- Phase 2：4~8 人天
- Phase 3：3~6 人天
- Phase 4：持续并行（每阶段至少 30% 时间投入测试）

---

## 7. 本文档对应当前“是否立即改代码”的结论

结论：**当前可先不改业务行为，先进入 Phase 1（可观测性统一）**。  
原因：风险最低、收益最高，且为后续拆分和策略升级打基础。

