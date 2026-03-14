# audio_agent

一个用于音频分析、硬件调试、决策执行与自动调优的项目，包含：

- 硬件抽象层（多后端）
- 信号分析层（FFT/动态范围/延迟/指标）
- 决策引擎（规则/策略/执行治理）
- API 服务与前端控制台
- 文档与示例脚本
- 辅助代理与实验脚本（fandai 等）

---

## 快速开始

安装依赖：

```bash
pip install -r requirements.txt
```

启动后端：

```bash
uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
```

访问前端：

- http://127.0.0.1:9000/

---

## 当前阶段状态（里程碑摘要）

- **Phase 1：已完成**
  - 事件模型统一、request_id/trace_id 贯通、统一错误结构落地
- **Phase 2：收尾中**
  - `audio_tune` 已模块化拆分，异常治理完成，待补部分模块级单测
- **Phase 3：已完成（P3-1/P3-2/P3-3）**
  - 已新增 `ContextAwarePolicy`（cooldown / capabilities 过滤 / 冲突消解）
  - 已支持通过环境变量灰度切换策略（`DECISION_POLICY`）
  - 已完成 history 语义统一（`timestamp/request_id/trace_id/status/latency_ms`）
- **Phase 4：进行中（核心回归护栏已补强）**
  - 已覆盖执行链路：幂等/重试/熔断打开与恢复
  - 已新增 API 契约快照测试（execute/audio_tune/audit 稳定字段）
  - 待补：audio_tune 非 JSON 回退边界补强
- **Phase 2.5：计划中**
  - 调音精度优化（多目标评分、自适应步长、最佳步回滚等）

详细计划见：`docs/agent_architecture_and_plan.md`

---

## 根目录结构（已归类）

详细见：`docs/project_structure.md`

核心目录：

- `audio_agent/`：主业务代码（analysis / decision / hardware / api / app / mcp）
- `frontend/`：前端页面与脚本
- `tests/`：测试用例
- `examples/`：示例脚本
- `docs/`：MkDocs 文档
- `docs_sphinx/`：Sphinx 文档

辅助与工具：

- `fandai/`：代理与模型接入相关脚本（独立工具性质）
- `.github/`：CI 工作流
- `.idea/`、`.vscode/`：IDE 配置

根级脚本文件：

- `analyze.py`：音频对比调用脚本（独立脚本）
- `test.py`：接口试验脚本（独立脚本）

---

## 文档入口

- 快速开始：`docs/getting-started.md`
- 架构说明：`docs/agent_architecture.md`
- 架构与阶段计划：`docs/agent_architecture_and_plan.md`
- 分析层：`docs/analysis.md`
- 硬件层：`docs/hardware.md`
- 决策层：`docs/decision.md`
- 事件模型：`docs/event_schema.md`
- 错误码：`docs/error_codes.md`
- 音频调优接口：`docs/audio_tune.md`
- 项目结构归类：`docs/project_structure.md`

---

## 说明

本次仅做“归类与说明整理”，不移动现有文件路径，避免影响：

- import 路径
- 测试与 CI
- 外部脚本调用
