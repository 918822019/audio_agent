# audio_agent.domain.agent 分层说明

> 目标：在不破坏现有接口的前提下，明确 `domain/agent` 内部职责边界，形成稳定的分层约束。

## 1. 当前分层（逻辑分层）

在 `audio_agent/domain/agent` 内采用“编排层 + 阶段层 + 基础层 + 模型层”的逻辑分层：

### A. 编排层（Orchestration）
- `orchestrator.py`
- `stages.py`（门面导出）
- `stages_finalize.py`（runtime + early_stop + finalize 聚合导出）

职责：
- 串联阶段执行顺序
- 维护主循环生命周期
- 通过门面调用具体 stage，避免上层直接耦合细节模块

---

### B. 阶段层（Stage Services）
- `stages_runtime.py`
- `stages_evaluate.py`
- `stages_early_stop.py`
- `stages_strategy.py`
- `stages_strategy_select.py`
- `stages_strategy_state.py`
- `stages_commit.py`
- `stages_eventing.py`

职责：
- 承载每个阶段的业务规则
- 处理“评估 / 早停 / 策略 / 提交 / 事件”单一职责逻辑
- 通过参数和状态对象协作，避免隐藏全局依赖

---

### C. 基础层（Domain Utilities）
- `helpers.py`

职责：
- 提供无状态、可复用的通用计算与兼容逻辑
- 不持有运行态，不依赖具体 stage

---

### D. 模型层（Domain Model）
- `types.py`
- `design.py`

职责：
- `types.py`：运行期状态模型（`RuntimeState` / `BestState` / `CounterState`）
- `design.py`：运行请求与依赖注入契约（`AgentRunRequest` / `AgentRuntimeDesign` 等）

---

## 2. 依赖方向约束

推荐依赖方向（由上到下）：

1. 编排层 -> 阶段层 / 模型层 / 基础层  
2. 阶段层 -> 模型层 / 基础层  
3. 基础层 -> （无 domain 内部依赖）  
4. 模型层 -> （仅标准库 + typing + numpy）

禁止：
- 基础层反向依赖阶段层
- 模型层依赖阶段层
- 跨阶段“横向强耦合”导致循环引用

---

## 3. 对外暴露约定

建议上层（API/Application）仅依赖：

- `audio_agent.domain.agent.run_agent_tuning_core`
- `audio_agent.domain.agent.stages`（如确需阶段编排）

不建议上层直接 import 细粒度 `stages_*` 文件，以降低重构成本。

---

## 4. 与基础设施层边界

`audio_agent/api/tune/llm_adapter.py` 属于基础设施适配层（Infrastructure Adapter），不属于 domain 纯规则。  
domain 侧通过注入函数（例如 `llm_step_fn`）使用能力，不直接绑定具体 HTTP/SDK 细节。

---

## 5. 后续可演进目录（可选）

当你准备做“物理目录迁移”时，可按下面目标结构演进（当前仅规划，不立即迁移）：

