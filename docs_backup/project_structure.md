# 项目结构归类（精简版索引）

本文档用于快速定位模块，并明确文档与示例的分层方式。  
目标：降低“文件多、入口散”的理解成本。

---

## 1. 核心业务代码

### `audio_agent/`

- `audio_agent/analysis/`：频谱、动态、延迟、指标
- `audio_agent/decision/`：规则、策略、执行器、上下文
- `audio_agent/hardware/`：硬件抽象与后端
- `audio_agent/api/`：FastAPI 路由、事件、调优 API
- `audio_agent/app/`：应用装配、工厂、生命周期
- `audio_agent/mcp/`：能力探测与 MCP 相关

---

## 2. 前端

### `frontend/`

- 页面：`index.html`、`developer.html`、`user.html`
- 样式：`styles.css`、`control.css`
- 脚本：`control_core.js`、`actions.js`、`tuning.js` 等

---

## 3. 测试

### `tests/`

- `tests/unit/`
- `tests/integration/`
- `tests/contract/`
- 根目录遗留测试文件可逐步迁移到上述分层目录

---

## 4. 文档体系（重点）

### `docs/`（主文档）

建议阅读顺序：

1. `getting-started.md`
2. `agent_architecture.md`
3. 主题文档（hardware/analysis/decision/audio_tune）
4. 契约文档（event_schema/error_codes）
5. 计划文档（plan_completed / plan_pending）

> 详细导航分流与文档分层约定见 [docs/index.md](index.md)。

### `docs_sphinx/`（API 文档路线）

用于自动 API 文档生成；不作为新同学主入口。

---

## 5. 示例体系（重点）

### `examples/`

分层建议：

- 主入口：`run_backend.py`
- 常用：`list_devices.py`、`stream_demo.py`、`analyze_demo.py`、`decision_demo.py`
- 专项/实验：逐步归档到 `examples/legacy/`（建议）

---

## 6. 工具与辅助目录

- `fandai/`：模型代理/适配实验工具
- `.github/`：CI 配置
- `.idea/`、`.vscode/`：IDE 配置

---

## 7. 当前优化方向（文档与示例）

1. 入口继续收敛：README 只保留主路径
2. 文档去重：避免在多个文档重复同一说明
3. 示例分层：默认示例少而精，专项示例归档至 `examples/legacy/`
4. 导航统一：通过 `docs/index.md` 找目标内容
