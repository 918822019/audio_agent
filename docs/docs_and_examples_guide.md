# 文档与示例导航中枢

本文档用于降低“文档多、示例多、信息交叉”带来的阅读成本。  
建议把它当作“索引页 + 使用策略说明”。

---

## 1. 先看什么：按角色分流

### 1.1 新同学（第一次进入项目）

1. `README.md`
2. `docs/getting-started.md`
3. `docs/agent_architecture.md`
4. `docs/project_structure.md`

### 1.2 后端开发

1. `docs/development.md`
2. `docs/decision.md`
3. `docs/audio_tune.md`
4. `docs/event_schema.md` + `docs/error_codes.md`

### 1.3 前端/联调

1. `README.md`（入口与页面）
2. `docs/audio_tune.md`
3. `docs/event_schema.md`
4. `docs/error_codes.md`

### 1.4 运维/部署

1. `docs/getting-started.md`
2. `docs/windows-deployment.md`
3. `docs/development.md`（运行与测试规范）

---

## 2. 文档分层约定（减少重复）

- **L0 总入口（短）**  
  `README.md`：只放启动入口、阅读路径、关键命令

- **L1 快速上手（短）**  
  `docs/getting-started.md`：只放“能跑起来”的最小闭环

- **L2 主题文档（中）**  
  `docs/hardware.md` / `docs/analysis.md` / `docs/decision.md` / `docs/audio_tune.md`

- **L3 契约文档（稳定）**  
  `docs/event_schema.md` / `docs/error_codes.md`

- **L4 计划文档（演进）**  
  `docs/plan.md` / `docs/plan_completed.md` / `docs/plan_pending.md`

> 原则：上层文档不复述下层细节，只做链接与结论。

---

## 3. 示例分层约定（减少选择成本）

### 3.1 默认示例（推荐）

- `examples/run_backend.py`（唯一推荐启动入口）

### 3.2 常用功能示例（按需）

- `examples/list_devices.py`
- `examples/stream_demo.py`
- `examples/analyze_demo.py`
- `examples/decision_demo.py`

### 3.3 专项/实验示例（建议逐步归档）

- 如 `run_mic_realtime.py`、`run_virtual_realtime.py`、`macos_integration_test.py` 等  
- 推荐迁移方向：`examples/legacy/`（保留可查，不干扰主线）

---

## 4. 如何避免文档继续膨胀

新增文档前先判断：

1. 是否可在现有文档新增一个小节解决？
2. 是否只是阶段性计划（应写入 `plan_pending.md`）？
3. 是否会与 `README`/`getting-started`重复？

合并优先级：

- 先合并重复说明
- 再拆分超长主题文档
- 最后才新增文档文件

---

## 5. 维护清单（建议每月执行）

- 检查 README 链接是否失效
- 检查示例是否仍可运行（至少 `run_backend.py` + 1 个功能示例）
- 清理重复文档段落（同一概念只保留一个“权威来源”）
- 将“临时说明”迁移到对应正式文档
