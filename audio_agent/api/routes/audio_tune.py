# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/routes/audio_tune.py
"""兼容层：转发到 `audio_agent.backend.routes.audio_tune`。"""

from audio_agent.backend.routes import audio_tune as _audio_tune


router = _audio_tune.router
audio_tune_endpoint = _audio_tune.audio_tune_endpoint
audio_ab_judge_endpoint = _audio_tune.audio_ab_judge_endpoint
logger = _audio_tune.logger
tune_service = _audio_tune.tune_service
event_facade = _audio_tune.event_facade
_run_tune_service = getattr(_audio_tune, "_run_tune_service")
_handle_tune_success = getattr(_audio_tune, "_handle_tune_success")
_handle_tune_service_error = getattr(_audio_tune, "_handle_tune_service_error")
_handle_tune_exception = getattr(_audio_tune, "_handle_tune_exception")
handle_audio_tune_endpoint = _audio_tune.handle_audio_tune_endpoint
handle_audio_ab_judge_endpoint = _audio_tune.handle_audio_ab_judge_endpoint
urllib = _audio_tune.urllib
llm_adapter = _audio_tune.llm_adapter
TuneQueryContext = _audio_tune.TuneQueryContext
ABJudgeQueryContext = _audio_tune.ABJudgeQueryContext
parse_bool = _audio_tune.parse_bool
resolve_trace_ids = _audio_tune.resolve_trace_ids
text_preview = _audio_tune.text_preview
secret_present = _audio_tune.secret_present
normalize_mode = _audio_tune.normalize_mode
build_tune_query_context = _audio_tune.build_tune_query_context
build_ab_query_context = _audio_tune.build_ab_query_context
build_ab_service_io = _audio_tune.build_ab_service_io
emit_ab_success_summary = _audio_tune.emit_ab_success_summary
handle_ab_exception = _audio_tune.handle_ab_exception
emit_tune_chain_summary = _audio_tune.emit_tune_chain_summary
build_tune_success_summary_payload = _audio_tune.build_tune_success_summary_payload
build_tune_error_summary_payload = _audio_tune.build_tune_error_summary_payload
emit_tune_final_summary_trace = _audio_tune.emit_tune_final_summary_trace
TuneServiceResult = _audio_tune.TuneServiceResult

__all__ = [
    "router",
    "audio_tune_endpoint",
    "audio_ab_judge_endpoint",
    "logger",
    "tune_service",
    "event_facade",
    "_run_tune_service",
    "_handle_tune_success",
    "_handle_tune_service_error",
    "_handle_tune_exception",
    "handle_audio_tune_endpoint",
    "handle_audio_ab_judge_endpoint",
    "urllib",
    "llm_adapter",
    "TuneQueryContext",
    "ABJudgeQueryContext",
    "parse_bool",
    "resolve_trace_ids",
    "text_preview",
    "secret_present",
    "normalize_mode",
    "build_tune_query_context",
    "build_ab_query_context",
    "build_ab_service_io",
    "emit_ab_success_summary",
    "handle_ab_exception",
    "emit_tune_chain_summary",
    "build_tune_success_summary_payload",
    "build_tune_error_summary_payload",
    "emit_tune_final_summary_trace",
    "TuneServiceResult",
]
