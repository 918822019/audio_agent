# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/domain/agent/types.py
"""Agent 调参运行期状态数据结构定义。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


# 类 `BestState`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class BestState:
    """记录当前最优结果快照。"""

    score: float = float("inf")
    step: int = 0
    profile: dict[str, float] = field(default_factory=dict)
    features: dict[str, Any] | None = None
    evaluation: dict[str, Any] | None = None
    applied: np.ndarray | None = None


# 类 `CounterState`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class CounterState:
    """记录迭代过程中的计数器状态。"""

    no_improve_count: int = 0
    good_small_fluct_count: int = 0
    llm_invalid_count: int = 0
    forced_numeric_count: int = 0
    llm_cooldown_left: int = 0


# 类 `RuntimeState`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class RuntimeState:
    """调参主循环的完整运行态。"""

    steps: int
    step_min_ms: int
    profile: dict[str, float]
    history: list[dict[str, Any]]
    actions: list[dict[str, Any]]
    domain_events: list[dict[str, Any]]
    applied: np.ndarray
    final_features: dict[str, Any]
    final_evaluation: dict[str, Any]
    started_at: float
    llm_enabled: bool
    best: BestState
    counters: CounterState
    llm_invalid_error_codes: set[str]
    stop_reason: str = "max_steps_reached"
