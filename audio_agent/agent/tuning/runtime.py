# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/agent/tuning/runtime.py
from __future__ import annotations

import os
from contextlib import suppress
from functools import partial
from typing import Any, Callable, Mapping

import numpy as np

from audio_agent.analysis.constraints import AudioConstraintValidator
from audio_agent.api.services.tuning.audio.processing import (
    evaluate_step as _evaluate_step,
)
from audio_agent.api.services.tuning.audio.processing import (
    extract_features as _extract_features,
)
from audio_agent.api.services.tuning.tools import AGENT_TOOLS
from audio_agent.api.services.tuning.tools import ToolCallingSchemaGenerator
from audio_agent.api.services.tuning.tools import execute_tool
from audio_agent.api.services.tuning.tracing.instrumentation import (
    emit_event_compat as _emit_event_compat,
)
from audio_agent.api.style_presets import eq_target as get_eq_target
from audio_agent.api.tune import profile_optimizer
from audio_agent.domain.agent import AgentRunRequest
from audio_agent.domain.agent import AgentRuntimeDesign
from audio_agent.domain.agent import run_agent_tuning
from audio_agent.llm.tuning import adapter as llm_adapter


JsonDict = dict[str, Any]


def read_upload_bytes(upload_file: Any) -> bytes:
    """执行 `read_upload_bytes` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upload_file (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(upload_file, (bytes, bytearray)):
        return bytes(upload_file)

    if hasattr(upload_file, "file") and upload_file.file is not None:
        with suppress(Exception):
            upload_file.file.seek(0)
        data = upload_file.file.read()
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)

    if hasattr(upload_file, "read"):
        data = upload_file.read()
        if hasattr(data, "__await__"):
            raise RuntimeError("upload_file.read() returned awaitable in sync context")
        if isinstance(data, (bytes, bytearray)):
            return bytes(data)

    raise RuntimeError("unsupported upload_file type for sync read")


def resolve_style_and_target(
    *,
    prompt_text: str,
    llm_api_key: str,
    llm_parse_prompt_fn: Callable[..., JsonDict],
    style_target_center_db: Mapping[str, float],
) -> tuple[JsonDict, str, float]:
    """执行 `resolve_style_and_target` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    parsed_prompt = llm_parse_prompt_fn(
        prompt_text,
        api_key_override=(llm_api_key or None),
    )
    style_id = str(parsed_prompt.get("style_id") or "natural_chat")
    target_center = style_target_center_db.get(style_id, -47.0)
    return parsed_prompt, style_id, float(target_center)


def run_orchestrator(
    *,
    audio: np.ndarray,
    sr: int,
    prompt_text: str,
    parsed_prompt: dict[str, Any],
    prompt_feedback: str,
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    llm_enabled: bool,
    api_key_for_step: str,
    request_id: str,
    trace_id: str,
    filename: str,
    initial_profile: dict[str, float] | None = None,
) -> JsonDict:
    """运行orchestrator。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    request = AgentRunRequest(
        audio_data=audio,
        samplerate=sr,
        style_id=style_id,
        target_center=float(target_center),
        max_steps=int(max_steps),
        min_step_ms=int(min_step_ms),
        use_llm=llm_enabled,
        request_api_key=api_key_for_step,
        request_id=request_id,
        trace_id=trace_id,
        filename=filename,
        initial_profile=initial_profile,
    )
    eq_target = get_eq_target(style_id)
    bound_evaluate = partial(_evaluate_step, eq_target=eq_target)
    bound_numeric = partial(
        profile_optimizer.step_agent_profile,
        eq_target=eq_target,
    )
    design = AgentRuntimeDesign(
        apply_profile_fn=profile_optimizer.apply_agent_profile,
        extract_features_fn=_extract_features,
        evaluate_step_fn=bound_evaluate,
        numeric_step_fn=bound_numeric,
        llm_step_fn=lambda **kwargs: llm_adapter.llm_step_agent_profile(
            profile=kwargs["profile"],
            features=kwargs["features"],
            target_center_db=kwargs["target_center_db"],
            prompt_text=prompt_text,
            parsed_prompt=parsed_prompt,
            prompt_feedback=prompt_feedback,
            style_id=kwargs["style_id"],
            history=kwargs["history"],
            agent_tools=AGENT_TOOLS,
            execute_tool_fn=execute_tool,
            numeric_step_fn=bound_numeric,
            api_key_override=kwargs.get("api_key_override"),
            eq_target=eq_target,
        ),
        default_profile_fn=profile_optimizer.default_agent_profile,
        emit_event_fn=_emit_event_compat,
    )
    return run_agent_tuning(
        request=request,
        design=design,
    )


def validate_audio_with_phase1_constraints(
    audio: np.ndarray, sample_rate: int = 44100
) -> tuple[bool, dict]:
    """执行 `validate_audio_with_phase1_constraints` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        audio (Any): 参数说明。
        sample_rate (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    validator = AudioConstraintValidator()
    result = validator.validate_all_constraints(
        audio_input=audio,
        audio_output=audio,
        latency_ms=0,
    )
    return result["passed"], result


    return ToolCallingSchemaGenerator.get_all_schemas()
    """执行 `generate_phase1_tool_schemas` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """


    return ToolCallingSchemaGenerator.get_system_prompt()
    """获取phase1 system prompt。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """


def env_int(name: str, default: int, min_value: int, max_value: int) -> int:
    """执行 `env_int` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
        default (Any): 参数说明。
        min_value (Any): 参数说明。
        max_value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        value = int(os.environ.get(name, str(default)).strip())
    except Exception:
        value = int(default)
    return max(min_value, min(max_value, value))


__all__ = [
    "JsonDict",
    "read_upload_bytes",
    "resolve_style_and_target",
    "run_orchestrator",
    "validate_audio_with_phase1_constraints",
    "generate_phase1_tool_schemas",
    "get_phase1_system_prompt",
    "env_int",
]
