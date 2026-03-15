# Audio Agent（统一开发入口）

本项目是一个“音频采集 + 分析 + 决策 + 调音”的工程化工具箱。  
为降低认知成本，本文档作为唯一主入口：先跑起来，再按路径深入。

---

## 1. 最短路径：3 分钟跑起来

### 1.1 安装依赖

```bash
python -m pip install -r requirements.txt
```

### 1.2 启动后端（同时挂载前端）

```bash
python examples/run_backend.py
```

### 1.3 打开控制台

- http://127.0.0.1:9000/

---

## 2. 两类前端入口

- 开发者平台：`/static/developer.html`  
  用于完整调试（动作执行、审计、硬件、调优、AB评测等）。
- 使用者平台：`/static/user.html`  
  用于简化操作与实时观察。

---

## 3. 文档阅读顺序（推荐）

> 文档较多，请按下面顺序阅读，避免跳读导致重复信息负担。

1) `docs/getting-started.md`  
   快速上手与常见命令（最少必要信息）

2) `docs/docs_and_examples_guide.md`  
   文档与示例导航中枢（看全貌、找入口）

3) `docs/agent_architecture.md`  
   架构分层与调用关系

4) 领域文档（按需）  
   - `docs/hardware.md`
   - `docs/analysis.md`
   - `docs/decision.md`
   - `docs/audio_tune.md`
   - `docs/event_schema.md`
   - `docs/error_codes.md`

5) 开发与维护  
   - `docs/development.md`
   - `docs/project_structure.md`

6) 计划与进度  
   - `docs/plan.md`
   - `docs/plan_completed.md`
   - `docs/plan_pending.md`

---

## 4. 示例使用策略（避免示例过载）

当前约定：

- 默认只用：`examples/run_backend.py`
- 其它示例按“任务驱动”选择，不建议全跑一遍
- 历史/专项示例可逐步归档到 `examples/legacy/`（见计划文档）

常用示例（按需）：

- `examples/list_devices.py`：设备枚举
- `examples/stream_demo.py`：输入流基础验证
- `examples/analyze_demo.py`：分析模块最小例子
- `examples/decision_demo.py`：规则与策略链路

---

## 5. 测试分层（执行建议）

```bash
pytest -q
pytest -q -m unit
pytest -q -m integration
pytest -q -m contract
```

---

## 6. 一句话原则

- **入口单一**：启动只认 `examples/run_backend.py`
- **文档分层**：主线文档短，细节文档深
- **示例收敛**：默认示例少而精，历史示例归档
