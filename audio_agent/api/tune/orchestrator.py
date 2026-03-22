from __future__ import annotations

from typing import Any, Callable
import logging
import numpy as np

from audio_agent.domain.agent.design import AgentRunRequest, AgentRuntimeDesign
from audio_agent.domain.agent.orchestrator import run_agent_tuning_core


logger = logging.getLogger(__name__)


def run_agent_tuning(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    request_id: str,
    trace_id: str,
    filename: str,
    initial_profile: dict[str, float] | None = None,
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
    emit_event_fn: Callable[..., None],
) -> dict[str, Any]:
    request = AgentRunRequest(
        audio_data=audio_data,
        samplerate=samplerate,
        style_id=style_id,
        target_center=target_center,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        use_llm=use_llm,
        request_api_key=request_api_key,
        request_id=request_id,
        trace_id=trace_id,
        filename=filename,
        initial_profile=initial_profile,
    )
    design = AgentRuntimeDesign(
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
        default_profile_fn=default_profile_fn,
        emit_event_fn=emit_event_fn,
    )
    return run_agent_tuning_with_design(request=request, design=design)


def run_agent_tuning_with_design(
    *, request: AgentRunRequest, design: AgentRuntimeDesign
) -> dict[str, Any]:
    logger.info(
        "run_agent_tuning(api wrapper) start request_id=%s trace_id=%s filename=%s",
        request.request_id,
        request.trace_id,
        request.filename,
    )

    out = run_agent_tuning_core(
        audio_data=request.audio_data,
        samplerate=request.samplerate,
        style_id=request.style_id,
        target_center=request.target_center,
        max_steps=request.max_steps,
        min_step_ms=request.min_step_ms,
        use_llm=request.use_llm,
        request_api_key=request.request_api_key,
        initial_profile=request.initial_profile,
        apply_profile_fn=design.apply_profile_fn,
        extract_features_fn=design.extract_features_fn,
        evaluate_step_fn=design.evaluate_step_fn,
        numeric_step_fn=design.numeric_step_fn,
        llm_step_fn=design.llm_step_fn,
        default_profile_fn=design.default_profile_fn,
    )

    for evt in out.get("domain_events", []):
        if not isinstance(evt, dict):
            continue
        event_type = evt.get("event_type")
        payload = evt.get("payload")
        if not isinstance(event_type, str):
            continue
        design.emit_event_fn(
            event_type=event_type,
            request_id=request.request_id,
            trace_id=request.trace_id,
            payload=payload if isinstance(payload, dict) else {},
        )

    out.pop("domain_events", None)
    return out
