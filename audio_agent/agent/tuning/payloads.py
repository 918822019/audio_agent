# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/agent/tuning/payloads.py
from __future__ import annotations

from typing import Any

import numpy as np

from audio_agent.api.services.tuning.audio.processing import (
    wav_bytes_from_float64 as _wav_bytes_from_float64,
)
from audio_agent.api.services.tuning.responses import (
    builder as response_builder,
)


JsonDict = dict[str, Any]


def build_error_out(
    *, request_id: str, trace_id: str, code: str, message: str
) -> JsonDict:
    """构建error out。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "ok": False,
        "request_id": request_id,
        "trace_id": trace_id,
        "error": {"code": str(code), "message": str(message)},
    }


def build_agent_tune_success_out(
    *,
    result: dict[str, Any],
    sr: int,
    request_id: str,
    trace_id: str,
    requested_mode: str,
    resolved_mode: str,
    llm_enabled: bool,
    api_key_for_step: str,
    prompt_text: str,
    parsed_prompt: dict[str, Any],
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    total_elapsed: float,
) -> JsonDict:
    """构建agent tune success out。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    applied_audio = np.asarray(result.get("applied_audio"), dtype=np.float64)
    out_wav = _wav_bytes_from_float64(applied_audio, sr)

    out = response_builder.build_agent_response(
        request_id=request_id,
        trace_id=trace_id,
        requested_mode=requested_mode,
        resolved_mode=resolved_mode,
        use_llm=llm_enabled,
        request_api_key=api_key_for_step,
        prompt_text=prompt_text,
        parsed_prompt=parsed_prompt,
        style_id=style_id,
        target_center_db=float(target_center),
        steps=int(max_steps),
        step_min_ms=int(min_step_ms),
        total_elapsed_ms=float(total_elapsed),
        best_score=result.get("best_score"),
        best_step=result.get("best_step"),
        stop_reason=result.get("stop_reason"),
        agent_debug=result.get("agent_debug"),
        history=result.get("history") or [],
        actions=result.get("actions") or [],
        tuning_profile=result.get("profile") or {},
        features=result.get("final_features") or {},
        evaluation=result.get("final_evaluation") or {},
        auto_judge={},
        output_wav_bytes=out_wav,
    )
    out["mode_requested"] = requested_mode
    out["mode_resolved"] = resolved_mode
    return out


__all__ = [
    "JsonDict",
    "build_error_out",
    "build_agent_tune_success_out",
]
