# audio_agent.domain.agent 分层说明（进一步精简后）

当前目录采用三层：

## 1) Orchestration（编排层）
- `orchestrator.py`
- `orchestration/runner.py`
- `orchestration/step_context.py`（兼容占位）

职责：
- 维护主循环
- 按顺序调用 stage
- 汇总最终结果

## 2) Stage（阶段层）
- `stage/stages.py`（统一导出）
- `stage/stages_runtime.py`
- `stage/stages_evaluate.py`
- `stage/stages_early_stop.py`
- `stage/stages_strategy.py`
- `stage/stages_strategy_select.py`
- `stage/stages_strategy_state.py`
- `stage/stages_commit.py`
- `stage/stages_eventing.py`

职责：
- 每个阶段一个明确职责
- 通过参数和状态对象协作
- 不依赖 API/基础设施细节

## 3) Base / Model（基础与模型）
- `helpers.py`
- `types.py`
- `design.py`

职责：
- helpers：通用无状态函数
- types：运行期状态数据结构
- design：输入与依赖契约定义

---

## 依赖方向

- orchestration -> stage / types / helpers
- stage -> types / helpers
- helpers 与 model 不反向依赖 stage

---

## 对外入口

建议上层仅依赖：

- `audio_agent.domain.agent.run_agent_tuning_core`
- `audio_agent.domain.agent.stages`（如需阶段编排）

---

## 边界说明

LLM 具体 SDK / HTTP 调用属于基础设施层，domain 通过 `llm_step_fn` 注入能力，不直接绑定实现细节。
