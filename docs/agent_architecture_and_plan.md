# Audio Agent 架构说明

本文档仅描述当前代码架构，不包含计划、里程碑或任务清单。

执行进度与任务拆分请查看：

- `docs/plan_completed.md`
- `docs/plan_pending.md`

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
- **api**：对外暴露 HTTP/WebSocket，驱动调音流程并广播事件。

---

## 2. 关键模块拆解

### 2.1 决策层（核心 Agent 基座）

#### 2.1.1 `Rule` / `RuleSet`

- `Rule.predicate(metrics)` 判定是否触发。
- 触发后可产出 `RuleResult`，包含：`rule`、`action`、`priority`、`cooldown`、`meta`。

#### 2.1.2 `Policy`

- 默认策略为 `SimplePolicy`：按 priority 排序并截断前 N 个动作。
- 已存在 `ContextAwarePolicy`：支持 cooldown 检查、capabilities 过滤、同名动作冲突消解。

#### 2.1.3 `ActionExecutor`

提供执行治理能力：

- 幂等（idempotency cache + TTL）
- 重试（max_retries）
- 超时（timeout_ms）
- 熔断（连续失败阈值 + open window）
- 审计日志（audit deque）
- 执行事件通知（notifier）

#### 2.1.4 `DecisionEngine`

- 输入：metrics + context
- 流程：`rules.evaluate_results` -> `policy.select` -> `executor.execute`
- 可注入 `capabilities`，并写入 `hw_info["mcp_capabilities"]`

### 2.2 调音路由（`audio_agent/api/audio_tune.py`）

调音流程是“迭代式调优”：

1. 解析 prompt（关键词或 LLM）
2. 生成/更新 profile（增益、压缩、EQ）
3. 应用到音频并提取特征
4. 评估偏差（是否达标）
5. 决定继续迭代或停止

并带两层回退：

- LLM 失败 -> 数值策略 fallback
- 主流程失败 -> direct 模式 fallback

### 2.3 应用装配层（`app`）

- `ApplicationFactory`：后端候选、硬件探测、决策引擎实例化、策略构建
- `Application`：start/stop 生命周期、probe 缓存、日志缓冲与输出

### 2.4 硬件抽象层（`hardware`）

- 抽象接口：`AudioHardwareInterface`
- 多后端适配：`sounddevice`、`coreaudio`、`windows`、`linux`、`mock`、`miniaudio_virtual`

---

## 3. 典型调用链

1. API 接收请求并构造上下文
2. 分析层产出指标
3. 决策层筛选动作并执行
4. 执行结果进入审计并通过事件广播

---

## 4. 当前架构优点

1. 分层清晰，模块边界大体合理。
2. 执行治理能力齐全（幂等/重试/熔断/审计）。
3. 调音链路具备可用性优先的 fallback 机制。
4. 硬件能力探测与注入路径已打通。

---

## 5. 当前架构风险点

1. `audio_tune.py` 仍有聚合复杂度，后续可继续下沉细分逻辑。
2. policy 的历史与能力约束利用可以继续增强。
3. history 与审计字段语义仍可进一步统一。
4. API 与 decision 的事件模型仍有标准化空间。
