"""Agent 运行所需的输入与依赖抽象定义。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

import numpy as np


ApplyProfileFn = Callable[[np.ndarray, dict[str, float]], np.ndarray]
ExtractFeaturesFn = Callable[[np.ndarray, int], dict[str, Any]]
EvaluateStepFn = Callable[[dict[str, Any], float], dict[str, Any]]
NumericStepFn = Callable[..., dict[str, float]]
LlmStepFn = Callable[..., dict[str, Any]]
DefaultProfileFn = Callable[[], dict[str, float]]
EmitEventFn = Callable[..., None]


@dataclass(frozen=True)
class UserIntent:
    """用户对目标声音的结构化偏好。"""

    warmth: float | None = None
    clarity: float | None = None
    brightness: float | None = None
    vocal_presence: float | None = None
    dynamic_naturalness: float | None = None
    loudness_preference: float | None = None
    sibilance_tolerance: float | None = None
    notes: str | None = None


@dataclass(frozen=True)
class AgentRunRequest:
    """一次调参运行请求的数据载体。"""

    audio_data: np.ndarray
    samplerate: int
    style_id: str
    target_center: float
    max_steps: int
    min_step_ms: int
    use_llm: bool
    request_api_key: str
    request_id: str
    trace_id: str
    filename: str
    initial_profile: dict[str, float] | None = None
    user_intent: UserIntent | None = None


@dataclass(frozen=True)
class AgentRuntimeDesign:
    """运行时依赖注入集合（DSP、评估、策略与事件上报）。"""

    apply_profile_fn: ApplyProfileFn
    extract_features_fn: ExtractFeaturesFn
    evaluate_step_fn: EvaluateStepFn
    numeric_step_fn: NumericStepFn
    llm_step_fn: LlmStepFn
    default_profile_fn: DefaultProfileFn
    emit_event_fn: EmitEventFn
