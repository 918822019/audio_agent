# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/domain/agent/design.py
"""兼容导出：转发到 orchestrator 中贴近主流程的契约定义。"""

from __future__ import annotations

from .orchestrator import AgentRunRequest, AgentRuntimeDesign, UserIntent
from .orchestrator import ApplyProfileFn, DefaultProfileFn, EmitEventFn
from .orchestrator import EvaluateStepFn, ExtractFeaturesFn
from .orchestrator import LlmStepFn, NumericStepFn

__all__ = [
    "ApplyProfileFn",
    "ExtractFeaturesFn",
    "EvaluateStepFn",
    "NumericStepFn",
    "LlmStepFn",
    "DefaultProfileFn",
    "EmitEventFn",
    "UserIntent",
    "AgentRunRequest",
    "AgentRuntimeDesign",
]
