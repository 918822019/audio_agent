"""Agent 编排单步上下文构建。"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np

from ..types import RuntimeState


@dataclass(frozen=True)
class StepContext:
    """单步评估后可复用的上下文数据。"""

    step: int
    step_started_at: float
    applied: np.ndarray
    features: dict[str, Any]
    evaluation: dict[str, Any]
    combined_score: float


def apply_step_state_to_runtime(
    *,
    runtime: RuntimeState,
    step: int,
    step_started_at: float,
    step_state: dict[str, Any],
) -> StepContext:
    """同步阶段输出到运行态，并返回统一上下文对象。"""

    applied = step_state["applied"]
    features = step_state["features"]
    evaluation = step_state["evaluation"]
    combined_score = float(step_state["combined_score"])

    runtime.applied = applied
    runtime.final_features = features
    runtime.final_evaluation = evaluation

    return StepContext(
        step=step,
        step_started_at=step_started_at,
        applied=applied,
        features=features,
        evaluation=evaluation,
        combined_score=combined_score,
    )
