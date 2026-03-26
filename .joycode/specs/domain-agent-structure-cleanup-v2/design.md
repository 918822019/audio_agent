# 设计文档

## 1. 技术架构

### 1.1 技术选型
- 前端技术栈: 沿用现有 `frontend` 静态页面与 WebSocket 调试页面，本次重构不修改前端实现。
- 后端技术栈: Python 3 + FastAPI（调用层）+ `numpy` + `dataclasses` + `typing`，保持现有依赖不新增框架。
- 数据存储: 不引入新数据库；`domain/agent` 运行态数据以内存对象为主，结果通过既有返回结构和日志链路传递。
- 部署环境: 沿用当前后端部署方式（本地开发 + 现有服务进程），不新增部署组件。

### 1.2 系统架构
- 架构图 (PlantUML):

```plantuml
@startuml
package "API Services" {
  [agent_api.py]
}
package "Domain Agent Orchestration" {
  [run_agent_tuning_core]
  [orchestration.runner]
}
package "Domain Agent Stages" {
  [stages_runtime]
  [stages_evaluate]
  [stages_early_stop]
  [stages_strategy]
  [stages_commit]
  [stages_finalize]
}
package "Domain Base & Model" {
  [helpers.py]
  [types.py]
  [design.py]
}
[agent_api.py] --> [run_agent_tuning_core]
[run_agent_tuning_core] --> [orchestration.runner]
[orchestration.runner] --> [stages_runtime]
[orchestration.runner] --> [stages_evaluate]
[orchestration.runner] --> [stages_early_stop]
[orchestration.runner] --> [stages_strategy]
[orchestration.runner] --> [stages_commit]
[orchestration.runner] --> [stages_finalize]
[stages_runtime] --> [types.py]
[stages_evaluate] --> [helpers.py]
[stages_strategy] --> [helpers.py]
[stages_commit] --> [helpers.py]
@enduml
```

- 核心模块描述:
  - 编排层: 仅负责步骤顺序、循环生命周期、阶段调用和停止条件汇总。
  - 阶段层: 按“初始化/评估/早停/策略/提交/收尾”拆分单一职责函数。
  - 基础层: 放置纯函数工具、兼容逻辑与通用计算，不承载流程状态。
  - 模型层: 定义运行态数据结构与依赖注入契约，不包含流程控制。

- 技术依赖关系:
  - 允许: 编排层依赖阶段层、基础层、模型层。
  - 允许: 阶段层依赖基础层、模型层。
  - 禁止: 模型层依赖阶段层；基础层依赖编排层或阶段层。
  - 禁止: 阶段模块之间形成循环导入。

## 2. 详细设计

### 2.1 前端设计
- 本次重构范围仅 `domain/agent`，前端 UI 组件与路由不改动。
- 调试面板消费的事件字段与返回 payload 结构保持兼容。
- 若内部字段重命名，仅允许在 domain 内部映射，不向前端泄漏变更。

### 2.2 后端设计
- API 接口设计 (RESTful 标准):
  - 不新增、不删除 API 路由。
  - `audio_agent.domain.agent.run_agent_tuning_core` 继续作为唯一公共运行入口。
  - 入口函数参数与返回字典字段保持兼容，调用方无需改造。

- 数据模型设计 (ER 图):

```plantuml
@startuml
entity RuntimeState
entity BestState
entity CounterState
entity AgentRunRequest
entity AgentRuntimeDesign
RuntimeState -- BestState
RuntimeState -- CounterState
RuntimeState -- AgentRunRequest
RuntimeState -- AgentRuntimeDesign
@enduml
```

- 业务逻辑设计:
  - 保留现有阶段函数契约，新增编排内部模块承接循环细节，`orchestrator.py` 仅作为兼容门面。
  - 编排逻辑按“每步上下文构建、阶段执行、停止判定、结果收敛”拆分为可单测函数。
  - LLM 与 numeric 回退策略仍由阶段层负责，编排层只处理调用顺序与状态传递。
  - 任何异常或兜底路径需落在对应阶段，不把阶段细节泄漏到 API 层。

- 安全解决方案设计:
  - `request_api_key` 仅在必要调用路径内使用，不写入 history 与事件明文。
  - 保持现有敏感信息脱敏与日志分层策略，不新增明文输出。
  - 重构过程中禁止扩大外部可见字段，防止调试信息越界暴露。

### 2.3 目录结构设计
- 目标目录结构:

```text
audio_agent/domain/agent/
  __init__.py
  orchestrator.py              # 对外兼容入口（薄门面）
  orchestration/
    __init__.py
    runner.py                  # 主循环编排实现
    step_context.py            # 单步上下文与状态传递对象
  stage/
    stages.py                  # 阶段门面导出
    stages_runtime.py
    stages_evaluate.py
    stages_early_stop.py
    stages_strategy.py
    stages_commit.py
    stages_eventing.py
    stages_finalize.py
  helpers.py
  types.py
  design.py
```

- 迁移策略:
  - 第一步: 抽取编排辅助函数到 `orchestration` 子目录，不改变公共入口函数签名。
  - 第二步: 将 `orchestrator.py` 改为薄门面，调用 `orchestration.runner`。
  - 第三步: 清理跨层导入并补充依赖约束检查。
  - 第四步: 执行关键回归测试，确认返回字段与行为一致。

## 3. 质量保证
- 测试策略:
  - 以 `run_agent_tuning_core` 兼容测试为主，覆盖初始化、早停、LLM回退、提交停止、最终汇总。
  - 为新抽取的编排函数补充单元测试，验证输入输出契约与状态流转。
  - 复用现有 API 集成测试验证调用链不受影响。

- 性能优化计划:
  - 保持“函数拆分不增加重复计算”原则，避免同一步内重复提取特征。
  - 对比重构前后每步耗时统计字段，确认无明显性能回退。

- 安全保护措施:
  - 维持现有日志脱敏与错误边界，确保异常信息不包含敏感参数。
  - 对新增内部模块执行静态检查，防止不必要的外部导出。

- 监控和告警计划:
  - 继续使用现有 trace 与 llm 调用日志，观察 stop_reason 分布变化。
  - 在重构上线窗口内重点监控关键接口成功率与平均耗时。