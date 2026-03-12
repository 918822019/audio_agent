---
title: audio_agent 文档
---

# audio_agent

![docs badge](https://img.shields.io/badge/docs-stable-brightgreen) ![python badge](https://img.shields.io/badge/python-3.8%2B-blue)

`audio_agent` 是一个用于声卡诊断与调优的工具箱，包含：

- 跨平台音频设备访问（硬件抽象层）
- 实时及离线信号分析（频谱、动态范围、延迟测量）
- 规则与策略驱动的自动决策引擎

快速上手示例：

```bash
python -m pip install -r requirements.txt
PYTHONPATH=$PWD python examples/analyze_usage.py
```

推荐阅读顺序：

1. [快速开始](getting-started.md)
2. [架构](agent_architecture.md)
3. 模块说明：`硬件抽象层` / `信号分析层` / `决策引擎`
4. [开发与维护](development.md)

如果需要在本地预览（需要安装 mkdocs-material）：

```bash
python -m pip install mkdocs-material
python -m mkdocs serve
```
