# audio_agent

`audio_agent` 是一个用于声卡诊断与调优的 Python 项目，包含硬件抽象、信号分析与决策引擎。

## 快速开始

```bash
pip install -r requirements.txt
PYTHONPATH=$PWD python examples/list_devices.py
PYTHONPATH=$PWD python examples/analyze_demo.py
PYTHONPATH=$PWD pytest -q
```

## 文档入口

- MkDocs 站点文档：`docs/`
- 站点主页：`docs/index.md`
- 快速开始：`docs/getting-started.md`
- 模块说明：`docs/hardware.md`、`docs/analysis.md`、`docs/decision.md`
- 架构说明：`docs/agent_architecture.md`

本地预览文档：

```bash
mkdocs serve
```

## 代码结构

- `audio_agent/hardware/`：设备抽象与后端
- `audio_agent/analysis/`：频谱/电平/延迟分析
- `audio_agent/decision/`：规则、策略、动作执行
- `examples/`：示例脚本
- `tests/`：测试

## 说明

- 代码目录中的模块 `README` 提供简要概览。
- 详细文档以 `docs/` 为主，避免多处重复维护。
