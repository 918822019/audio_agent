# Audio Agent（统一开发入口）

`audio_agent` 是一个“音频采集 + 指标分析 + 决策执行 + 调音联调”的工程化工具箱。  
本 README 是仓库唯一主入口：优先保证你能快速跑通，再按模块深入。

## 0. 项目简介（快速理解）

audio_agent 实现：

- 音频采集（实时/离线）
- DSP 与特征提取（FFT、谱能量、动态范围、延迟等）
- 检索增强生成（RAG）+ LLM 语义理解
- 规则/模型驱动决策，输出硬件控制、前端反馈、告警/日志

产品分层：

- 开源版（OSS）：面向小主播/个人，基础DSP、示例、前端；建议 MIT/Apache
- 专业版（Enterprise）：面向工会/MCN/企业，多租户、监控、私有知识库、SLA、闭源扩展

更多细节见：

- `docs/项目介绍.md`
- `docs/拆分方案.md`

---

## 1. 项目目标与能力边界

### 1.1 目标

- 提供从音频输入到调优动作执行的完整链路
- 为后端 API 与前端调试面板提供统一运行入口
- 支持“真实设备 / 模拟数据 / 集成测试”三类开发路径

### 1.2 当前核心能力

- 音频分析：FFT、RMS、峰值、动态范围、延迟估算
- 决策执行：规则评估、策略选择、动作执行与历史记录
- 硬件抽象：设备枚举、流读取、多后端适配
- API + 前端：FastAPI 服务 + `frontend/` 静态页面挂载
- 扩展层：LLM 模型代理与请求工具（AB 评测/调优请求）

---

## 2. 快速开始（最短可运行路径）

### 2.1 环境要求

- Python 3.10+
- macOS / Linux / Windows
- 建议使用虚拟环境

### 2.2 安装依赖

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

### 2.3 启动项目（唯一推荐入口）

```bash
python examples/run_backend.py
```

启动后访问：

- 主页：http://127.0.0.1:9000/
- 开发者平台：http://127.0.0.1:9000/static/developer.html
- 使用者平台：http://127.0.0.1:9000/static/user.html

> 说明：`examples/run_backend.py` 是默认开发入口；其它脚本用于专项调试，不替代该入口。

### 2.4 LLM 代理环境变量（按需）

如果你会使用 `audio_agent/extensions/llm_models/` 或请求工具脚本，请先配置：

```bash
export JD_UPSTREAM_API_KEY="<your_api_key>"
```

可选项：

- `JD_UPSTREAM_BASE`：上游 API Base（默认 `http://ai-api.jdcloud.com/v1`）
- `JD_UPSTREAM_CHAT_URL`：`model.py` 使用的 chat/completions 完整 URL
- `JD_UPSTREAM_MODEL`：`model.py` 默认转发模型名

---

## 3. 仓库结构与职责

### 3.0 路径判定规则（先看这 4 条）

当你看到多个相似目录时，按以下规则判断“该改哪里”：

1. 业务主实现优先在 `audio_agent/` 下修改。
2. `audio_agent/extensions/*` 是当前扩展主路径；根目录 `extensions/` 是兼容层。
3. `audio_agent/api/services/tuning/*` 是调优 canonical 路径；
   `audio_agent.api.services.tuning_service` 等旧导入通过包级兼容别名保留。
4. 页面资源优先使用 `frontend/controls/` 与 `frontend/styles/`；
   `frontend/` 根下同名文件保留为兼容入口。

如果只做一件事：**优先改 canonical 路径，不新增对 shim 的依赖**。

### 3.1 后端核心目录

- `audio_agent/api/`：HTTP/WebSocket 路由、事件广播、调音编排
- `audio_agent/api/services/tuning/`：调优服务主目录（推荐业务入口）
- `audio_agent/app/`：应用装配、生命周期与依赖注入
- `audio_agent/analysis/`：频谱/动态/延迟等指标计算
- `audio_agent/decision/`：规则、策略、执行器与动作治理
- `audio_agent/hardware/`：硬件抽象、输入流、平台后端
- `audio_agent/mcp/`：硬件能力桥接与 MCP 相关能力

### 3.1.1 Agent 业务开发推荐入口（高层 API）

如果你希望专注在 Agent 行为，不下钻底层实现，优先使用：

- `audio_agent.api.services.tuning.run_agent_tune`
- `audio_agent.api.services.tuning.parse_agent_prompt`
- `audio_agent.api.services.tuning.judge_agent_ab`

这些入口已经屏蔽了 `tuning_llm` 内部实现细节。

### 3.2 扩展与兼容

- `audio_agent/extensions/llm_models/`：LLM 模型代理
- `audio_agent/extensions/request_tools/`：AB 评测与调优请求工具
- `audio_agent/extensions/assets/`：扩展相关非 Python 资产
- 根目录 `extensions/`：历史兼容层（shim），仅用于旧导入兼容

### 3.3 前端与测试

- `frontend/`：页面、脚本、样式、控制面板模块
- `frontend/controls/`：前端控制脚本 canonical 路径
- `frontend/styles/`：前端样式 canonical 路径
- `examples/`：官方示例（含启动、分析、联调、集成）
- `tests/`：`unit / integration / contract / smoke` 分层测试

---

## 4. 常用开发命令

### 4.1 运行与联调

```bash
# 默认联调入口（后端 + 前端静态页面）
python examples/startup/run_backend.py

# 设备枚举
python examples/hardware/list_devices.py

# 分析链路最小示例
python examples/analysis/analyze_demo.py

# 决策链路示例
python examples/decision/decision_demo.py
```

兼容说明：根目录 `examples/*.py` 旧命令仍可运行，但 canonical 路径
以上述分组目录为准。

更多示例见：`examples/README.md`。

### 4.2 测试

```bash
pytest -q
pytest -q -m unit
pytest -q -m integration
pytest -q -m contract
```

常用 marker（见 `pytest.ini`）：

- `unit`：纯函数/模块级测试
- `integration`：跨模块链路测试
- `contract`：API/数据结构契约测试
- `api / decision / tune / hardware / events / style`：按领域筛选

### 4.3 文档与结构校验

```bash
# 项目结构约束校验
python tools/validate_structure.py

# 一键链路检查（结构 + 分层测试 + 全量测试 + 启动冒烟）
bash tools/check_e2e.sh

# 仅做测试，不拉起服务
SKIP_RUNTIME=1 bash tools/check_e2e.sh
```

---

## 5. 文档阅读路径（按角色）

当前文档收敛到 `docs/` 主文档体系，建议按需阅读：

### 5.1 新同学

1. `README.md`
2. `docs/guides/快速开始.md`
3. `docs/architecture/架构与模块.md`

### 5.2 后端开发

1. `docs/architecture/架构与模块.md`
2. `docs/architecture/音频调优.md`
3. `docs/项目计划.md`

### 5.3 全量导航入口

- `docs/导航/文档入口.md`

---

## 6. 架构迁移说明（2026-03-18）

### 6.1 已完成迁移

- `fandai/` → `audio_agent/extensions/llm_models/`
- `audio_agent/request/` → `audio_agent/extensions/request_tools/`
- `audio_agent.request` 仅保留包级兼容导出，`audio_agent.request.*` 子模块 shim 已移除
- 根目录 `extensions/` 收敛为兼容层
- `audio_agent/mcp/` 收敛为兼容层（canonical 在 `audio_agent/hardware/`）
- 旧 API shim 已继续收缩；当前仅保留 `audio_agent/api/audio_tune_handlers.py` 作为顶层兼容转发

### 6.2 自定义代码导入改造示例

```python
# 旧
from fandai.fandai import ...
from audio_agent.request.ab_judge import ...

# 新
from audio_agent.extensions.llm_models.fandai import ...
from audio_agent.extensions.request_tools.ab_judge import ...
```

完整说明见：`docs/migration/架构迁移说明.md`。

### 6.3 结构门禁（兼容层）

`tools/validate_structure.py` 目前会校验：

- 根目录 `extensions/`：仅允许 Python shim，且必须转发到 `audio_agent.extensions.*`
- `audio_agent/request/`：仅允许 shim，且必须转发到 `audio_agent.extensions.request_tools.*`
- `audio_agent/mcp/`：仅允许 shim，且必须转发到 `audio_agent.hardware.*`
- 旧 API shim：`audio_agent/api/audio_tune_handlers.py` 必须转发到 `audio_agent.api.routes.audio_tune`

---

## 7. 常见问题（FAQ）

### 7.1 端口无法访问（9000）

- 确认启动命令在项目根目录执行
- 检查是否有进程占用 9000 端口
- 必要时修改 `run_backend.py` 或 `uvicorn` 端口后重试

### 7.2 麦克风/输入设备不可用

- 检查系统麦克风权限
- 确认设备未被其他应用独占
- 先运行 `python examples/list_devices.py` 验证设备可见性

### 7.3 导入错误（`ModuleNotFoundError`）

- 确保已安装依赖：`python -m pip install -r requirements.txt`
- 确保当前目录为项目根目录再执行脚本

---

## 8. 开发约定（简版）

- 启动入口统一：`examples/run_backend.py`
- 文档入口统一：`README.md` + `docs/导航/文档入口.md`
- 示例使用策略：按任务选择，不建议一次性全跑
- 结构变更后先执行：`python tools/validate_structure.py`

---

## 9. 依赖说明

运行时依赖（`requirements.txt`）：

- `sounddevice`, `numpy`, `scipy`
- `fastapi`, `uvicorn[standard]`
- `miniaudio`

开发依赖（`requirements-dev.txt`，按需安装）：

- `mkdocs`, `mkdocs-material`
- `sphinx`, `sphinx-rtd-theme`
- `black`, `flake8`
