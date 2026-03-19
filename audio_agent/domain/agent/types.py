from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np


@dataclass
class BestState:
    score: float = float("inf")
    step: int = 0
    profile: dict[str, float] = field(default_factory=dict)
    features: dict[str, Any] | None = None
    evaluation: dict[str, Any] | None = None
    applied: np.ndarray | None = None


@dataclass
class CounterState:
    no_improve_count: int = 0
    good_small_fluct_count: int = 0
    llm_invalid_count: int = 0
    forced_numeric_count: int = 0
    llm_cooldown_left: int = 0


@dataclass
class RuntimeState:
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
