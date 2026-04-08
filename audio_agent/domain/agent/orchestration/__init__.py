# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/domain/agent/orchestration/__init__.py
"""保留包结构以兼容既有导入路径。

包级导出直接绑定 canonical loop，避免再经过 `runner.py` 多跳一层。
`runner.py` 仅保留给更深的历史导入路径使用。
"""

from ..orchestrator import run_agent_tuning_core as run_agent_tuning_loop

__all__: list[str] = ["run_agent_tuning_loop"]
