# 项目结构归类（根目录快速索引）

本文档用于快速定位各模块所在目录。

---

## 1. 核心业务代码

### `audio_agent/`

主业务包，按职责分层：

- `audio_agent/analysis/`：信号分析（fft、dynamics、latency、metrics）
- `audio_agent/decision/`：规则、策略、执行器、上下文
- `audio_agent/hardware/`：硬件抽象与后端（mock/sounddevice/coreaudio/windows/linux/miniaudio_virtual）
- `audio_agent/api/`：FastAPI 接口、事件广播、调优路由
- `audio_agent/app/`：应用装配、工厂、生命周期管理
- `audio_agent/mcp/`：MCP 相关能力探测

---

## 2. 接口与前端

### `frontend/`

前端静态资源：

- 页面：`index.html`、`developer.html`、`user.html`
- 脚本：`control_core.js`、`actions.js`、`tuning.js`、`audio_tune.js` 等
- 样式：`styles.css`、`control.css`

---

## 3. 测试与示例

### `tests/`

主测试目录（API、集成、契约、回归）。

### `examples/`

示例脚本（设备枚举、分析 demo、流 demo、后端运行等）。

---

## 4. 文档

### `docs/`

MkDocs 文档源文件（架构、模块说明、部署、开发维护等）。

### `docs_sphinx/`

Sphinx 文档源文件与配置（API 文档路线）。

---

## 5. 工具与辅助目录

### `fandai/`

代理/模型接入工具集合（独立于核心音频主链路）。

### `.github/`

CI 配置（如 `workflows/ci.yml`）。

### `.idea/`、`.vscode/`

IDE 配置文件（开发环境相关）。

---

## 6. 根目录脚本文件（当前建议）

这些文件目前在根目录，属于“临时/工具脚本”类别：

- `analyze.py`：音频文件 Base64 上传与模型对比分析脚本
- `test.py`：接口请求试验脚本

建议后续（可选）：

- 统一归入 `tools/` 或 `scripts/`（例如 `scripts/experiments/`）
- 但迁移前需同步更新调用说明，避免影响现有使用习惯

---

## 7. 根目录配置文件归类

- 依赖与构建：
  - `requirements.txt`
  - `requirements-dev.txt`
- 文档与站点：
  - `mkdocs.yml`
- 计划与说明：
  - `plan.md`
  - `agent_architecture.md`
- 版本控制与忽略：
  - `.gitignore`

---

## 8. 当前结论（轻量整理）

项目并非“完全无序”，主要问题是：

1. 根目录存在少量实验脚本（`analyze.py`、`test.py`）与主工程并列；
2. 文档入口分散（`docs`、`docs_sphinx`、根 markdown 并存）；
3. `fandai` 工具链与主工程耦合感较强（但实际可视为独立辅助模块）。

本次已完成“归类视图整理”，后续若要进一步整洁，可按“先文档、后迁移”的方式渐进处理。
