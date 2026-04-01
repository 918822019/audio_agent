# audio_agent.domain.agent 分层说明（精简版）

当前目录采用三层：

## 1) Orchestration（编排层）

- `orchestrator.py`
- `orchestration/runner.py`

职责：

- `orchestrator.py` 同时承载主入口、请求契约与核心循环，保证主流程可顺着读完
- 运行态初始化与最终收尾也收敛在 `orchestrator.py`，避免阅读主循环时再跳去 stage 文件找 setup/teardown
- `orchestration/__init__.py` 的包级导出已直接绑定 canonical loop，避免包导入再多跳一层
- `orchestration/runner.py` 仅保留历史别名，不再承载新逻辑
- 按顺序调用 stage 并汇总最终结果

## 2) Stage（阶段层）

- `stage/stages.py`（统一导出与实现）
- `stage/__init__.py`（门面导出）

职责：

- 每个阶段一个明确职责（在同一文件内分区）
- `stage/stages.py` 现在只保留迭代内的步骤逻辑，不再承载运行态 setup/teardown
- 通过参数和状态对象协作
- 不依赖 API/基础设施细节

兼容说明：

- `stage/stages_*.py` 为历史导入兼容壳文件，仅做符号转发，不承载业务逻辑
- 所有核心实现以 `stage/stages.py` 为准

## 3) Base / Model（基础与模型）

- `helpers.py`
- `types.py`

职责：

- helpers：兼容导出；真实工具实现落在 `utils.py`
- types：运行期状态数据结构

兼容说明：

- `design.py` 仅做契约转发，避免直接流程再多拆一层

---

## 依赖方向

- orchestration -> stage / types / helpers
- stage -> types / helpers
- helpers 与 model 不反向依赖 stage

---

## 对外入口

建议上层仅依赖：

- `audio_agent.domain.agent.run_agent_tuning`
- `audio_agent.domain.agent.run_agent_tuning_core`
- `audio_agent.domain.agent.stages`（如需阶段编排）

以下路径视为兼容层，不再作为新逻辑落点：

- `audio_agent.api.tune.orchestrator`
- `audio_agent.domain.agent.orchestration`
- `audio_agent.domain.agent.design`

---

## 边界说明

LLM 具体 SDK / HTTP 调用属于基础设施层，domain 通过 `llm_step_fn` 注入能力，不直接绑定实现细节。

额外约束：直接线性流程优先收敛在同一文件或同一层内，不为“语义好看”再拆一层仅转发模块。
