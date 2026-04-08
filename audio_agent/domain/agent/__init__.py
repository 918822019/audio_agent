# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/domain/agent/__init__.py
"""Agent 调参域对外导出。

当前暴露三层能力：
1) 统一业务入口：`run_agent_tuning`
2) 低层核心循环：`run_agent_tuning_core`
3) 领域编排门面：`stages`（用于域内/应用层按阶段编排，避免直接耦合具体 stage 文件）
"""

from .orchestrator import AgentRunRequest, AgentRuntimeDesign, UserIntent
from .orchestrator import run_agent_tuning, run_agent_tuning_core
from .stage import stages as stages

__all__ = [
    "AgentRunRequest",
    "AgentRuntimeDesign",
    "UserIntent",
    "run_agent_tuning",
    "run_agent_tuning_core",
    "stages",
]
