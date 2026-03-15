---
title: 智能声卡调试 Agent 架构
---

# 智能声卡调试 Agent 架构

本文描述当前仓库的实际分层与调用关系，用于指导开发、扩展与排障。

## 架构总览

```mermaid
graph TD
    A[应用层 examples/测试入口] --> B[决策层 decision]
    A --> C[硬件层 hardware]
    C --> D[平台后端 backends]
    A --> E[分析层 analysis]
    E --> B
    B --> F[动作执行/参数调整]
```

当前项目可抽象为 5 层：

- **API 编排层**：`audio_agent/api/*`
- **应用装配层**：`audio_agent/app/*`
- **决策层**：`audio_agent/decision/*`
- **分析层**：`audio_agent/analysis/*`
- **硬件抽象层**：`audio_agent/hardware/*`

---

## 分层职责

### 1) 应用层（入口层）

- 主要位于 `examples/`
- 负责组织采集、分析、决策的执行顺序
- 不承载复杂算法，仅做流程编排与结果展示

### 2) 硬件抽象层（`audio_agent/hardware`）

- 通过 `AudioHardwareInterface` 统一设备枚举与流打开接口
- 通过 `BufferedInputStream` 统一低延迟输入流读取路径
- 平台差异封装在 `backends/` 中，避免上层分支判断
- 多后端适配：`sounddevice`、`coreaudio`、`windows`、`linux`、`mock`、`miniaudio_virtual`

### 3) 分析层（`audio_agent/analysis`）

- 输入：音频帧或信号数组
- 输出：频谱、电平、动态范围、延迟等可决策指标（RMS/Peak/SNR/THD/Band/F0 等）
- 设计目标：函数式、可组合、低耦合

### 4) 决策层（`audio_agent/decision`）

- `Rule` / `RuleSet`：`Rule.predicate(metrics)` 判定是否触发，触发后产出 `RuleResult`（含 `rule`、`action`、`priority`、`cooldown`、`meta`）
- `Policy`：默认策略为 `SimplePolicy`（按 priority 排序并截断前 N 个）；`ContextAwarePolicy` 支持 cooldown 检查、capabilities 过滤、同名动作冲突消解
- `ActionExecutor`：执行动作并记录历史，提供完整执行治理能力：
  - 幂等（idempotency cache + TTL）
  - 重试（max_retries）
  - 超时（timeout_ms）
  - 熔断（连续失败阈值 + open window）
  - 审计日志（audit deque）
  - 执行事件通知（notifier）
- `DecisionEngine`：输入 metrics + context，流程为 `rules.evaluate_results` → `policy.select` → `executor.execute`，可注入 `capabilities`

### 5) API 编排层（`audio_agent/api`）

- 提供 HTTP / WebSocket 入口
- 编排调音链路（`/api/audio/tune`）与事件广播（`/ws/agent`）
- 统一 request_id / trace_id 与错误结构

### 6) 应用装配层（`audio_agent/app`）

- `ApplicationFactory`：后端候选、硬件探测、决策引擎实例化、策略构建（支持环境变量灰度切换）
- `Application`：start/stop 生命周期、probe 缓存、日志缓冲与输出

---

## 调音路由（`audio_agent/api/audio_tune.py`）

调音流程是"迭代式调优"：

1. 解析 prompt（关键词或 LLM）
2. 生成/更新 profile（增益、压缩、EQ）
3. 应用到音频并提取特征
4. 评估偏差（是否达标）
5. 决定继续迭代或停止

并带两层回退：
- LLM 失败 → 数值策略 fallback
- 主流程失败 → direct 模式 fallback

---

## 典型数据流

1. 入口脚本或 API 从硬件层拉取实时音频帧。
2. 分析层计算 `rms/peak/latency` 等指标。
3. 指标作为 `metrics` 输入决策层。
4. 决策层输出动作并执行，产生可追踪结果。
5. API 层将过程事件与结果返回前端。

---

## 设计边界

- 硬件层不关心分析算法细节。
- 分析层不关心设备与驱动细节。
- 决策层只依赖指标字典，不直接操作音频流。
- API 层不实现底层算法，只做编排与契约输出。

该边界可降低模块耦合，便于独立测试与替换实现。

---

## 当前架构优点

1. 分层清晰，模块边界大体合理。
2. 执行治理能力齐全（幂等/重试/熔断/审计）。
3. 调音链路具备可用性优先的 fallback 机制。
4. 硬件能力探测与注入路径已打通。

## 当前架构风险点

1. `audio_tune.py` 仍有聚合复杂度，后续可继续下沉细分逻辑。
2. policy 的历史与能力约束利用可以继续增强。
3. history 与审计字段语义仍可进一步统一。
4. API 与 decision 的事件模型仍有标准化空间。

---

## 后续演进方向

- 决策层继续强化 ContextAwarePolicy（cooldown/capability/history）
- 分析层增加更多稳定性指标（抖动、LUFS、THD）
- 调音链路进一步拆分 API 编排与响应构建
- 引入输入类型感知（speech/music/noise）切换调优策略权重
