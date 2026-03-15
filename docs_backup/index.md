---
title: audio_agent 文档
---

# audio_agent 文档入口

为降低阅读成本，文档已收敛为「一条主线 + 按需深入」。

---

## 推荐阅读路径（只看这几篇）

1. [快速开始](getting-started.md)
2. [架构](agent_architecture.md)
3. 主题文档（按需）
   - [硬件抽象层](hardware.md)
   - [信号分析层](analysis.md)
   - [决策引擎](decision.md)
   - [音频调优 API](audio_tune.md)
4. 契约文档
   - [事件结构](event_schema.md)
   - [错误码](error_codes.md)
5. 维护与计划
   - [开发与维护](development.md)
   - [项目结构索引](project_structure.md)
   - [已完成](plan_completed.md)
   - [待办](plan_pending.md)

---

## 按角色分流

### 新同学（第一次进入项目）
1. `README.md`
2. `docs/getting-started.md`
3. `docs/agent_architecture.md`
4. `docs/project_structure.md`

### 后端开发
1. `docs/development.md`
2. `docs/decision.md`
3. `docs/audio_tune.md`
4. `docs/event_schema.md` + `docs/error_codes.md`

### 前端/联调
1. `README.md`（入口与页面）
2. `docs/audio_tune.md`
3. `docs/event_schema.md`
4. `docs/error_codes.md`

### 运维/部署
1. `docs/getting-started.md`
2. `docs/windows-deployment.md`
3. `docs/development.md`

---

## 文档分层约定

| 层级 | 文件 | 职责 |
| :--- | :--- | :--- |
| L0 总入口 | `README.md` | 启动入口、阅读路径、关键命令 |
| L1 快速上手 | `getting-started.md` | 最小可运行闭环 |
| L2 主题文档 | `hardware/analysis/decision/audio_tune.md` | 一个主题的完整细节 |
| L3 契约文档 | `event_schema/error_codes.md` | 稳定字段与错误码，不混入计划内容 |
| L4 计划文档 | `plan_completed/plan_pending.md` | 里程碑与待办，不讲架构细节 |

> 原则：上层文档不复述下层细节，只做链接与结论。同一概念只保留一个"权威来源"。

---

## 示例分层约定

- **主入口**：`examples/run_backend.py`（唯一推荐启动入口，必须可用）
- **常用功能示例（按需）**：`list_devices.py`、`stream_demo.py`、`analyze_demo.py`、`decision_demo.py`
- **专项/实验示例**：`run_mic_realtime.py`、`macos_integration_test.py` 等，建议迁移至 `examples/legacy/`

---

## 如何避免文档继续膨胀

新增文档前先判断：
1. 是否可在现有文档新增一个小节解决？
2. 是否只是阶段性计划（应写入 `plan_pending.md`）？
3. 是否会与 `README`/`getting-started` 重复？

> 说明：部分历史文档已合并，避免重复维护与交叉阅读负担。
