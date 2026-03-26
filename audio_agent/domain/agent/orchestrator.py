from __future__ import annotations

from typing import Any

import numpy as np

from .design import (
    ApplyProfileFn,
    DefaultProfileFn,
    EvaluateStepFn,
    ExtractFeaturesFn,
    LlmStepFn,
    NumericStepFn,
)
from .orchestration import run_agent_tuning_loop


def run_agent_tuning_core(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    initial_profile: dict[str, float] | None,
    apply_profile_fn: ApplyProfileFn,
    extract_features_fn: ExtractFeaturesFn,
    evaluate_step_fn: EvaluateStepFn,
    numeric_step_fn: NumericStepFn,
    llm_step_fn: LlmStepFn,
    default_profile_fn: DefaultProfileFn,
    user_prompt: str | None = None,
) -> dict[str, Any]:
    """执行音频 Agent 调参主循环（兼容入口，内部转调编排层实现）。"""

    return run_agent_tuning_loop(
        audio_data=audio_data,
        samplerate=samplerate,
        style_id=style_id,
        target_center=target_center,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        use_llm=use_llm,
        request_api_key=request_api_key,
        initial_profile=initial_profile,
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=default_profile_fn,
        user_prompt=user_prompt,
    )
