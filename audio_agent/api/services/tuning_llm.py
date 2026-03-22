from __future__ import annotations

import json
import os
import time
import logging
from contextlib import suppress
from typing import Any, Callable

import numpy as np

from audio_agent.api import events as api_events
from audio_agent.domain.agent.design import AgentRunRequest, AgentRuntimeDesign
from functools import partial
from audio_agent.api.services.tuning.auto_judge import (
    apply_auto_judge as _apply_auto_judge,
)
from audio_agent.api.services.tuning.auto_judge import (
    auto_judge_rank as _auto_judge_rank,
)
from audio_agent.api.services.tuning.auto_judge import (
    build_iteration_entry as _build_iteration_entry,
)
from audio_agent.api.services.tuning.auto_judge import (
    refine_profile_for_next_round_with_cognition as _refine_with_cognition,
)
from audio_agent.api.services.tuning.audio_processing import (
    decode_audio_bytes as _decode_audio_bytes,
)
from audio_agent.api.services.tuning.audio_processing import (
    evaluate_step as _evaluate_step,
)
from audio_agent.api.services.tuning.audio_processing import (
    extract_features as _extract_features,
)
from audio_agent.api.services.tuning.response_payload import (
    build_agent_tune_success_out as _build_agent_tune_success_out,
)
from audio_agent.api.services.tuning.response_payload import (
    build_error_out as _build_error_out,
)
from audio_agent.api.services.tuning.instrumentation import (
    emit_event_compat as _emit_event_compat,
)
from audio_agent.api.services.tuning.instrumentation import (
    trace_emit as _trace_emit,
)
from audio_agent.api.services.tuning.instrumentation import (
    trace_span as _trace_span,
)
from audio_agent.api.services.tuning import ab_judge_service
from audio_agent.api.services.tuning import prompt_parse_service

# Phase 1: DSP operators and constraint validation
from audio_agent.analysis.dsp_operators import (
    DSPChain,
    CompressorOperator,
    EQOperator,
    ReverbOperator,
    LimiterOperator,
)
from audio_agent.analysis.constraint_validator import AudioConstraintValidator
from audio_agent.api.services.tuning.tool_calling import (
    ToolCallingSchemaGenerator,
    LLMToolIntegration,
)

from audio_agent.api.style_presets import eq_target as get_eq_target
from audio_agent.api.tune.contracts import STYLE_TARGET_CENTER_DB
from audio_agent.api.tune import llm_adapter
from audio_agent.api.tune import llm_parse_http
from audio_agent.api.tune import trace_logging
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
)
from audio_agent.api.tune import profile_optimizer
from audio_agent.api.tune import tools as agent_tools_mod
from audio_agent.api.tune import orchestrator


JsonDict = dict[str, Any]
"""
audio_agent.api.services.tuning_llm

用于音频调优的高阶服务辅助模块，负责：
- 请求解析与追踪
- 读取并解码上传的音频
- 调用 orchestrator/agent 执行调优循环
- 使用 LLM 解析风格提示
- 构建响应负载与 A/B 评判结果

本模块主要是薄包装层和适配器；实际的调优逻辑由 orchestrator
和 profile_optimizer 等模块完成。此处的文档字符串用于说明
主要函数的目的并帮助后续维护者理解模块间的数据流。
"""
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]

logger = logging.getLogger("audio_agent.api.services.tuning_llm")

SPAN_RUN_AUDIO_TUNE_ROOT = "tuning_llm.run_audio_tune"
SPAN_UPLOAD_READ = "upload.read"
SPAN_AUDIO_DECODE = "audio.decode"
SPAN_PROMPT_RESOLVE_STYLE = "prompt.resolve_style"
SPAN_ORCHESTRATOR_RUN = "orchestrator.run_agent_tuning"
SPAN_RESPONSE_BUILD = "response.build_agent_response"
SPAN_AUTO_JUDGE_INSPECT = "auto_judge.inspect"
SPAN_AUTO_JUDGE_DEGRADED = "auto_judge.degraded"
SPAN_AUTO_JUDGE_RAISE_ERROR = "auto_judge.raise_error"

SPAN_LLM_PARSE_ROOT = "tuning_llm.llm_parse_prompt"
SPAN_LLM_PARSE_HTTP = "llm_parse_prompt.http_call"
SPAN_LLM_PARSE_PARSE_RESPONSE = "llm_parse_prompt.parse_response"

API_KEY_MASK_MIN_LEN = 8


def _log_info(msg: str, *args: Any) -> None:
    trace_logging.log_info(logger, msg, *args)


def _log_warning(msg: str, *args: Any) -> None:
    trace_logging.log_warning(logger, msg, *args)


def _log_error(msg: str, *args: Any) -> None:
    trace_logging.log_error(logger, msg, *args)


def _read_upload_bytes(upload_file) -> bytes:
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


def _resolve_style_and_target(
    *, prompt_text: str, llm_api_key: str
) -> tuple[dict[str, Any], str, float]:
    parsed_prompt = llm_parse_prompt(
        prompt_text, api_key_override=(llm_api_key or None)
    )
    style_id = str(parsed_prompt.get("style_id") or "natural_chat")
    target_center = STYLE_TARGET_CENTER_DB.get(style_id, -47.0)
    return parsed_prompt, style_id, float(target_center)


def _run_orchestrator(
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
) -> dict[str, Any]:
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
    _eq_target = get_eq_target(style_id)
    _bound_evaluate = partial(_evaluate_step, eq_target=_eq_target)
    _bound_numeric = partial(
        profile_optimizer.step_agent_profile,
        eq_target=_eq_target,
    )
    design = AgentRuntimeDesign(
        apply_profile_fn=profile_optimizer.apply_agent_profile,
        extract_features_fn=_extract_features,
        evaluate_step_fn=_bound_evaluate,
        numeric_step_fn=_bound_numeric,
        llm_step_fn=lambda **kwargs: llm_adapter.llm_step_agent_profile(
            profile=kwargs["profile"],
            features=kwargs["features"],
            target_center_db=kwargs["target_center_db"],
            prompt_text=prompt_text,
            parsed_prompt=parsed_prompt,
            prompt_feedback=prompt_feedback,
            style_id=kwargs["style_id"],
            history=kwargs["history"],
            agent_tools=agent_tools_mod.AGENT_TOOLS,
            execute_tool_fn=agent_tools_mod.execute_tool,
            numeric_step_fn=_bound_numeric,
            api_key_override=kwargs.get("api_key_override"),
            eq_target=_eq_target,
        ),
        default_profile_fn=profile_optimizer.default_agent_profile,
        emit_event_fn=_emit_event_compat,
    )
    return orchestrator.run_agent_tuning_with_design(
        request=request,
        design=design,
    )


def _validate_audio_with_phase1_constraints(
    audio: np.ndarray, sample_rate: int = 44100
) -> tuple[bool, dict]:
    """
    Phase 1: Validate audio output using constraint validation.

    Args:
        audio: Audio data to validate
        sample_rate: Sample rate in Hz

    Returns:
        (passed, validation_report)
    """
    validator = AudioConstraintValidator()
    result = validator.validate_all_constraints(
        audio_input=audio, audio_output=audio, latency_ms=0
    )
    return result["passed"], result


def _generate_phase1_tool_schemas() -> list[dict]:
    """
    Phase 1: Generate LLM tool schemas for DSP operators.

    Returns list of OpenAI-compatible Function Calling schemas
    that enable LLM to control DSP operators.
    """
    return ToolCallingSchemaGenerator.get_all_schemas()


def _get_phase1_system_prompt() -> str:
    """
    Phase 1: Get system prompt for LLM with DSP tool guidance.

    Returns instruction prompt for Claude/GPT with tool usage guidelines
    and safety constraints.
    """
    return ToolCallingSchemaGenerator.get_system_prompt()


def _env_int(name: str, default: int, min_value: int, max_value: int) -> int:
    try:
        value = int(os.environ.get(name, str(default)).strip())
    except Exception:
        value = int(default)
    return max(min_value, min(max_value, value))


def run_audio_tune(
    *,
    upload_file: Any,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    logger: Any,
) -> JsonDict:
    started = time.perf_counter()
    requested_mode = str(mode or "agent")
    resolved_mode = "agent"
    root_span = SPAN_RUN_AUDIO_TUNE_ROOT

    _log_info(
        "run_audio_tune_enter request_id=%s trace_id=%s mode=%s "
        "max_steps=%s min_step_ms=%s prompt_len=%s use_llm=%s "
        "llm_api_key_present=%s",
        request_id,
        trace_id,
        requested_mode,
        max_steps,
        min_step_ms,
        len(str(prompt or "").strip()),
        use_llm,
        bool(str(llm_api_key or "").strip()),
    )

    with _trace_span(
        request_id=request_id,
        trace_id=trace_id,
        root_span=root_span,
        span=root_span,
        kind="service",
        io_in={
            "filename": getattr(upload_file, "filename", "upload.wav"),
            "requested_mode": requested_mode,
            "max_steps": max_steps,
            "min_step_ms": min_step_ms,
            "prompt_len": len(str(prompt or "").strip()),
            "use_llm": use_llm,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
    ):
        try:
            with _trace_span(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_UPLOAD_READ,
                parent_span=root_span,
                kind="io",
            ):
                raw = _read_upload_bytes(upload_file)
            _log_info("run_audio_tune_upload_read_ok bytes=%s", len(raw))
        except Exception as e:
            logger.exception("run_audio_tune.upload_read_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="upload_read_failed",
                message=str(e),
            )

        if not raw:
            logger.error("run_audio_tune.empty_upload")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="empty_upload",
                message="uploaded file is empty",
            )

        try:
            with _trace_span(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_AUDIO_DECODE,
                parent_span=root_span,
                kind="io",
                io_in={"raw_bytes_len": len(raw)},
            ):
                audio, sr = _decode_audio_bytes(raw)
            _log_info(
                "run_audio_tune_audio_decode_ok samplerate=%s samples=%s",
                sr,
                int(np.asarray(audio).size),
            )
        except Exception as e:
            logger.exception("run_audio_tune.audio_decode_failed")
            return _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="audio_decode_failed",
                message=str(e),
            )

        prompt_text = str(prompt or "").strip()
        with _trace_span(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=SPAN_PROMPT_RESOLVE_STYLE,
            parent_span=root_span,
            kind="compute",
            io_in={"prompt_len": len(prompt_text)},
        ):
            parsed_prompt, style_id, target_center = _resolve_style_and_target(
                prompt_text=prompt_text,
                llm_api_key=llm_api_key,
            )
        _log_info(
            "run_audio_tune_style_resolved style_id=%s target_center=%s",
            style_id,
            target_center,
        )

        llm_enabled = str(use_llm or "true").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        # 确保 .env 文件已加载，再回退到环境变量——
        # server 启动时不一定通过 python-dotenv 加载 .env，
        # llm_adapter.maybe_load_env_file() 会惰性补充。
        llm_adapter.maybe_load_env_file()
        api_key_for_step = str(llm_api_key or "").strip() or os.environ.get(
            "LLM_API_KEY", ""
        )
        _log_info(
            "run_audio_tune_llm_flags llm_enabled=%s api_key_present=%s",
            llm_enabled,
            bool(api_key_for_step),
        )

        max_rounds = _env_int("AUTO_TUNE_MAX_ROUNDS", 3, 1, 6)
        selected_out: JsonDict | None = None
        last_out: JsonDict | None = None
        selected_round = 1
        selected_rank = (-1, float("-inf"), 0.0)
        next_profile_seed: dict[str, float] | None = None
        refinement_note = ""
        refinement_cognition: JsonDict = {}
        iteration_history: list[JsonDict] = []

        for round_index in range(1, max_rounds + 1):
            round_started = time.perf_counter()
            try:
                with _trace_span(
                    request_id=request_id,
                    trace_id=trace_id,
                    root_span=root_span,
                    span=SPAN_ORCHESTRATOR_RUN,
                    parent_span=root_span,
                    kind="compute",
                    io_in={
                        "style_id": style_id,
                        "target_center_db": target_center,
                        "samplerate": sr,
                        "samples": int(np.asarray(audio).size),
                        "llm_enabled": llm_enabled,
                        "round": round_index,
                        "max_rounds": max_rounds,
                        "seeded": bool(next_profile_seed),
                    },
                ):
                    result = _run_orchestrator(
                        audio=audio,
                        sr=sr,
                        prompt_text=prompt_text,
                        parsed_prompt=parsed_prompt,
                        prompt_feedback=refinement_note,
                        style_id=style_id,
                        target_center=target_center,
                        max_steps=int(max_steps),
                        min_step_ms=int(min_step_ms),
                        llm_enabled=llm_enabled,
                        api_key_for_step=api_key_for_step,
                        request_id=request_id,
                        trace_id=trace_id,
                        filename=getattr(
                            upload_file,
                            "filename",
                            "upload.wav",
                        ),
                        initial_profile=next_profile_seed,
                    )
                _log_info(
                    "run_audio_tune_orchestrator_ok round=%s result_keys=%s",
                    round_index,
                    (
                        list(result.keys())
                        if isinstance(result, dict)
                        else type(result).__name__
                    ),
                )
            except Exception as e:
                logger.exception("run_audio_tune.orchestrator_failed")
                return _build_error_out(
                    request_id=request_id,
                    trace_id=trace_id,
                    code="orchestrator_failed",
                    message=str(e),
                )

            round_elapsed = (time.perf_counter() - round_started) * 1000.0
            total_elapsed = (time.perf_counter() - started) * 1000.0
            with _trace_span(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_RESPONSE_BUILD,
                parent_span=root_span,
                kind="compute",
            ):
                out = _build_agent_tune_success_out(
                    result=result,
                    sr=sr,
                    request_id=request_id,
                    trace_id=trace_id,
                    requested_mode=requested_mode,
                    resolved_mode=resolved_mode,
                    llm_enabled=llm_enabled,
                    api_key_for_step=api_key_for_step,
                    prompt_text=prompt_text,
                    parsed_prompt=parsed_prompt,
                    style_id=style_id,
                    target_center=target_center,
                    max_steps=int(max_steps),
                    min_step_ms=int(min_step_ms),
                    total_elapsed=float(total_elapsed),
                )

            if isinstance(out, dict):
                _apply_auto_judge(
                    out=out,
                    prompt_text=prompt_text,
                    raw=raw,
                    upload_file=upload_file,
                    api_key_for_step=api_key_for_step,
                    request_id=request_id,
                    trace_id=trace_id,
                    make_ab_judge_result_fn=make_ab_judge_result,
                    notify_fn=api_events.notify,
                    err_builder=_build_error_out,
                )
                out["iteration_round"] = round_index

            last_out = out
            auto_judge = out.get("auto_judge") if isinstance(out, dict) else None
            iteration_history.append(
                _build_iteration_entry(
                    round_index=round_index,
                    round_elapsed_ms=round_elapsed,
                    profile_seed=next_profile_seed,
                    refinement_note=refinement_note,
                    out=out,
                    cognition=refinement_cognition,
                )
            )

            rank = _auto_judge_rank(
                auto_judge if isinstance(auto_judge, dict) else None
            )
            if selected_out is None or rank > selected_rank:
                selected_out = out
                selected_round = round_index
                selected_rank = rank

            if isinstance(auto_judge, dict) and auto_judge.get("ok") is True:
                winner = str(auto_judge.get("winner") or "").strip().lower()
                if winner == "after":
                    _log_info(
                        "run_audio_tune_iteration_stop " "round=%s reason=after_better",
                        round_index,
                    )
                    break

            next_profile_seed, refinement_note, refinement_cognition = (
                _refine_with_cognition(
                    current_profile=(out.get("tuning_profile") or {}),
                    auto_judge=(auto_judge if isinstance(auto_judge, dict) else None),
                    prompt_text=prompt_text,
                )
            )
            if next_profile_seed is None:
                _log_info(
                    "run_audio_tune_iteration_stop round=%s reason=%s",
                    round_index,
                    refinement_note,
                )
                break

        out = (
            selected_out
            or last_out
            or _build_error_out(
                request_id=request_id,
                trace_id=trace_id,
                code="tune_iteration_failed",
                message="iteration did not produce output",
            )
        )

        if isinstance(out, dict):
            total_elapsed = (time.perf_counter() - started) * 1000.0
            out["total_elapsed_ms"] = round(float(total_elapsed), 2)
            out["iteration_count"] = len(iteration_history)
            out["final_selected_round"] = int(selected_round)
            out["iteration_history"] = iteration_history
            if iteration_history and selected_round <= len(iteration_history):
                selected_item = iteration_history[selected_round - 1]
                out["agent_cognition"] = dict((selected_item.get("cognition") or {}))
            if isinstance(out.get("agent_debug"), dict):
                out["agent_debug"]["outer_rounds"] = len(iteration_history)
                out["agent_debug"]["selected_round"] = int(selected_round)

        _log_info(
            "run_audio_tune_out_built ok=%s mode=%s keys=%s",
            bool(out.get("ok")) if isinstance(out, dict) else None,
            out.get("mode") if isinstance(out, dict) else None,
            list(out.keys()) if isinstance(out, dict) else type(out).__name__,
        )

        auto_judge = out.get("auto_judge") if isinstance(out, dict) else None
        _log_info(
            "run_audio_tune_auto_judge_raw type=%s value=%s",
            type(auto_judge).__name__,
            json.dumps(auto_judge, ensure_ascii=False, default=str),
        )

        if isinstance(auto_judge, dict):
            _log_info(
                "run_audio_tune_auto_judge_fields enabled=%s ok=%s "
                "error_code=%s reason=%s",
                bool(auto_judge.get("enabled")),
                bool(auto_judge.get("ok")),
                str(auto_judge.get("error_code") or ""),
                str(auto_judge.get("reason") or ""),
            )

            _trace_emit(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_AUTO_JUDGE_INSPECT,
                parent_span=root_span,
                stage="summary",
                status="ok",
                kind="summary",
                fields={
                    "enabled": bool(auto_judge.get("enabled")),
                    "ok": bool(auto_judge.get("ok")),
                    "error_code": str(auto_judge.get("error_code") or ""),
                    "reason": str(auto_judge.get("reason") or ""),
                },
                io={
                    "out": {
                        "auto_judge": {
                            "enabled": bool(auto_judge.get("enabled")),
                            "ok": bool(auto_judge.get("ok")),
                            "error_code": str(auto_judge.get("error_code") or ""),
                            "reason": str(auto_judge.get("reason") or ""),
                            "error_detail": str(auto_judge.get("error_detail") or ""),
                            "provider_error": str(
                                auto_judge.get("provider_error") or ""
                            ),
                        }
                    }
                },
            )

        if (
            isinstance(auto_judge, dict)
            and auto_judge.get("enabled")
            and not auto_judge.get("ok")
        ):
            raw_error_code = str(
                auto_judge.get("error_code") or "ab_judge_failed"
            ).strip()
            reason = str(auto_judge.get("reason") or "ab_judge_failed").strip()

            if (
                raw_error_code == "ab_judge_unknown"
                and reason == "ab_judge_missing_result"
            ):
                error_code = "ab_judge_failed"
            else:
                error_code = raw_error_code or "ab_judge_failed"

            error_detail = str(auto_judge.get("error_detail") or "").strip()
            provider_error = str(auto_judge.get("provider_error") or "").strip()
            if not error_detail and reason == "ab_judge_missing_result":
                error_detail = "auto_judge result missing from response"

            message = f"ab_judge_failed: reason={reason}"
            if error_detail:
                message += f" | detail={error_detail}"
            if provider_error:
                message += f" | provider_error={provider_error}"

            _log_info(
                "run_audio_tune_auto_judge_decision error_code=%s "
                "reason=%s detail=%s provider_error=%s",
                error_code,
                reason,
                error_detail,
                provider_error,
            )

            _log_warning(
                "auto_judge_failed_degraded error_code=%s reason=%s "
                "error_detail=%s provider_error=%s",
                error_code,
                reason,
                error_detail,
                provider_error,
            )
            _trace_emit(
                request_id=request_id,
                trace_id=trace_id,
                root_span=root_span,
                span=SPAN_AUTO_JUDGE_DEGRADED,
                parent_span=root_span,
                stage="summary",
                status="ok",
                kind="summary",
                fields={
                    "error_code": error_code,
                    "reason": reason,
                },
                io={
                    "out": {
                        "degraded": True,
                        "continue_main_tune": True,
                        "message": message,
                    }
                },
            )

        _trace_emit(
            request_id=request_id,
            trace_id=trace_id,
            root_span=root_span,
            span=root_span,
            stage="summary",
            status="ok",
            kind="summary",
            io={
                "out": {
                    "ok": bool(out.get("ok")),
                    "mode": out.get("mode"),
                    "history_len": len(out.get("history") or []),
                    "actions_len": len(out.get("actions") or []),
                    "best_step": out.get("best_step"),
                    "best_score": out.get("best_score"),
                    "stop_reason": out.get("stop_reason"),
                    "total_elapsed_ms": round(float(total_elapsed), 2),
                }
            },
        )

        _log_info(
            "run_audio_tune_exit ok=%s total_elapsed_ms=%.2f",
            bool(out.get("ok")) if isinstance(out, dict) else None,
            float(total_elapsed),
        )
        return out


def llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> JsonDict:
    return prompt_parse_service.run_llm_parse_prompt(
        prompt=prompt,
        api_key_override=api_key_override,
        parse_style_from_prompt_fn=parse_style_from_prompt,
        current_trace_ids_fn=trace_logging.current_trace_ids,
        trace_span_fn=_trace_span,
        trace_emit_fn=_trace_emit,
        log_info_fn=_log_info,
        log_warning_fn=_log_warning,
        infer_api_style_from_url_fn=llm_parse_http.infer_api_style_from_url,
        build_prompt_parse_payload_fn=(llm_parse_http.build_prompt_parse_payload),
        parse_openai_style_response_fn=(llm_parse_http.parse_openai_style_response),
        span_root=SPAN_LLM_PARSE_ROOT,
        span_http=SPAN_LLM_PARSE_HTTP,
        span_parse_response=SPAN_LLM_PARSE_PARSE_RESPONSE,
        api_key_mask_min_len=API_KEY_MASK_MIN_LEN,
    )


def make_ab_judge_result(
    *,
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    before_mime_type: str | None,
    after_mime_type: str | None,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn: NotifyFn,
    err_builder: ErrBuilderFn,
) -> JsonDict:
    return ab_judge_service.run_make_ab_judge_result(
        prompt=prompt,
        before_bytes=before_bytes,
        after_bytes=after_bytes,
        mime_type=mime_type,
        before_mime_type=before_mime_type,
        after_mime_type=after_mime_type,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
        notify_fn=notify_fn,
        err_builder=err_builder,
        log_error_fn=_log_error,
    )
