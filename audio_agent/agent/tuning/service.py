# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/agent/tuning/service.py
from __future__ import annotations

from functools import partial
from typing import Any, Callable

from audio_agent.agent.tuning import flow as audio_tune_flow
from audio_agent.agent.tuning import payloads as workflow_payloads
from audio_agent.agent.tuning import runtime as audio_tune_runtime
from audio_agent.api import events as api_events
from audio_agent.api.services.tuning.audio.processing import (
    decode_audio_bytes as _decode_audio_bytes,
)
from audio_agent.api.services.tuning.judgement import (
    auto_judge as judgement_auto_judge,
)
from audio_agent.api.services.tuning.judgement import ab_judge_service
from audio_agent.api.services.tuning.tracing.instrumentation import (
    trace_emit as _trace_emit,
)
from audio_agent.api.services.tuning.tracing.instrumentation import (
    trace_span as _trace_span,
)
from audio_agent.api.tune.contracts import STYLE_TARGET_CENTER_DB
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
)
from audio_agent.llm.tuning import adapter as llm_adapter
from audio_agent.llm.tuning import prompt_parse as llm_prompt_parse
from audio_agent.logs import current_trace_ids
from audio_agent.logs import get_logger
from audio_agent.logs import log_error as emit_log_error
from audio_agent.logs import log_info as emit_log_info
from audio_agent.logs import log_warning as emit_log_warning


JsonDict = dict[str, Any]
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]

logger = get_logger("audio_agent.agent.tuning.service")
_llm_logger = get_logger("audio_agent.llm.tuning.prompt_parse_service")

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

_log_info = partial(emit_log_info, logger)
_log_warning = partial(emit_log_warning, logger)
_llm_log_info = partial(emit_log_info, _llm_logger)
_llm_log_warning = partial(emit_log_warning, _llm_logger)


def _log_error(msg: str, *args: Any, **fields: Any) -> None:
    """执行 `_log_error` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        msg (Any): 参数说明。
        *args (Any): 参数说明。
        **fields (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    request_id = fields.pop("request_id", None)
    trace_id = fields.pop("trace_id", None)
    emit_log_error(
        logger,
        msg,
        *args,
        request_id=request_id,
        trace_id=trace_id,
        fields=(fields or None),
    )


build_error_out = workflow_payloads.build_error_out
_build_error_out = build_error_out

build_agent_tune_success_out = workflow_payloads.build_agent_tune_success_out
_build_agent_tune_success_out = build_agent_tune_success_out

read_upload_bytes = audio_tune_runtime.read_upload_bytes
_read_upload_bytes = read_upload_bytes


def _resolve_style_and_target(
    *, prompt_text: str, llm_api_key: str
) -> tuple[dict[str, Any], str, float]:
    """执行 `_resolve_style_and_target` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return audio_tune_runtime.resolve_style_and_target(
        prompt_text=prompt_text,
        llm_api_key=llm_api_key,
        llm_parse_prompt_fn=llm_parse_prompt,
        style_target_center_db=STYLE_TARGET_CENTER_DB,
    )


run_orchestrator = audio_tune_runtime.run_orchestrator
_run_orchestrator = run_orchestrator

validate_audio_with_phase1_constraints = (
    audio_tune_runtime.validate_audio_with_phase1_constraints
)
_validate_audio_with_phase1_constraints = validate_audio_with_phase1_constraints

generate_phase1_tool_schemas = audio_tune_runtime.generate_phase1_tool_schemas
_generate_phase1_tool_schemas = generate_phase1_tool_schemas

get_phase1_system_prompt = audio_tune_runtime.get_phase1_system_prompt
_get_phase1_system_prompt = get_phase1_system_prompt

env_int = audio_tune_runtime.env_int
_env_int = env_int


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
    """运行audio tune。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    spans = audio_tune_flow.AudioTuneFlowSpans(
        root=SPAN_RUN_AUDIO_TUNE_ROOT,
        upload_read=SPAN_UPLOAD_READ,
        audio_decode=SPAN_AUDIO_DECODE,
        prompt_resolve_style=SPAN_PROMPT_RESOLVE_STYLE,
        orchestrator_run=SPAN_ORCHESTRATOR_RUN,
        response_build=SPAN_RESPONSE_BUILD,
        auto_judge_inspect=SPAN_AUTO_JUDGE_INSPECT,
        auto_judge_degraded=SPAN_AUTO_JUDGE_DEGRADED,
    )
    return audio_tune_flow.run_audio_tune(
        upload_file=upload_file,
        mode=mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
        logger=logger,
        read_upload_bytes_fn=_read_upload_bytes,
        decode_audio_bytes_fn=_decode_audio_bytes,
        resolve_style_and_target_fn=_resolve_style_and_target,
        maybe_load_env_file_fn=llm_adapter.maybe_load_env_file,
        env_int_fn=_env_int,
        run_orchestrator_fn=_run_orchestrator,
        build_agent_tune_success_out_fn=_build_agent_tune_success_out,
        apply_auto_judge_fn=judgement_auto_judge.apply_auto_judge,
        auto_judge_rank_fn=judgement_auto_judge.auto_judge_rank,
        build_iteration_entry_fn=judgement_auto_judge.build_iteration_entry,
        refine_with_cognition_fn=(
            judgement_auto_judge.refine_profile_for_next_round_with_cognition
        ),
        make_ab_judge_result_fn=make_ab_judge_result,
        notify_fn=api_events.notify,
        build_error_out_fn=_build_error_out,
        trace_span_fn=_trace_span,
        trace_emit_fn=_trace_emit,
        log_info_fn=_log_info,
        log_warning_fn=_log_warning,
        spans=spans,
    )


def llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> JsonDict:
    """执行 `llm_parse_prompt` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        prompt (Any): 参数说明。
        api_key_override (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return llm_prompt_parse.run_llm_parse_prompt(
        prompt=prompt,
        api_key_override=api_key_override,
        parse_style_from_prompt_fn=parse_style_from_prompt,
        current_trace_ids_fn=current_trace_ids,
        trace_span_fn=_trace_span,
        trace_emit_fn=_trace_emit,
        log_info_fn=_llm_log_info,
        log_warning_fn=_llm_log_warning,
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
    """执行 `make_ab_judge_result` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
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


__all__ = [
    "JsonDict",
    "NotifyFn",
    "ErrBuilderFn",
    "logger",
    "SPAN_RUN_AUDIO_TUNE_ROOT",
    "SPAN_UPLOAD_READ",
    "SPAN_AUDIO_DECODE",
    "SPAN_PROMPT_RESOLVE_STYLE",
    "SPAN_ORCHESTRATOR_RUN",
    "SPAN_RESPONSE_BUILD",
    "SPAN_AUTO_JUDGE_INSPECT",
    "SPAN_AUTO_JUDGE_DEGRADED",
    "SPAN_AUTO_JUDGE_RAISE_ERROR",
    "SPAN_LLM_PARSE_ROOT",
    "SPAN_LLM_PARSE_HTTP",
    "SPAN_LLM_PARSE_PARSE_RESPONSE",
    "API_KEY_MASK_MIN_LEN",
    "_log_info",
    "_log_warning",
    "_log_error",
    "build_error_out",
    "_build_error_out",
    "build_agent_tune_success_out",
    "_build_agent_tune_success_out",
    "read_upload_bytes",
    "_read_upload_bytes",
    "_resolve_style_and_target",
    "run_orchestrator",
    "_run_orchestrator",
    "validate_audio_with_phase1_constraints",
    "_validate_audio_with_phase1_constraints",
    "generate_phase1_tool_schemas",
    "_generate_phase1_tool_schemas",
    "get_phase1_system_prompt",
    "_get_phase1_system_prompt",
    "env_int",
    "_env_int",
    "run_audio_tune",
    "llm_parse_prompt",
    "make_ab_judge_result",
]
