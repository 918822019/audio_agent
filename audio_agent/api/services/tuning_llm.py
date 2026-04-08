# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning_llm.py
"""兼容 shim：真实 agent 调优服务已迁到 `audio_agent.agent.tuning.service`。"""

from audio_agent.agent.tuning.service import API_KEY_MASK_MIN_LEN
from audio_agent.agent.tuning.service import ErrBuilderFn
from audio_agent.agent.tuning.service import JsonDict
from audio_agent.agent.tuning.service import NotifyFn
from audio_agent.agent.tuning.service import SPAN_AUDIO_DECODE
from audio_agent.agent.tuning.service import SPAN_AUTO_JUDGE_DEGRADED
from audio_agent.agent.tuning.service import SPAN_AUTO_JUDGE_INSPECT
from audio_agent.agent.tuning.service import SPAN_AUTO_JUDGE_RAISE_ERROR
from audio_agent.agent.tuning.service import SPAN_LLM_PARSE_HTTP
from audio_agent.agent.tuning.service import SPAN_LLM_PARSE_PARSE_RESPONSE
from audio_agent.agent.tuning.service import SPAN_LLM_PARSE_ROOT
from audio_agent.agent.tuning.service import SPAN_ORCHESTRATOR_RUN
from audio_agent.agent.tuning.service import SPAN_PROMPT_RESOLVE_STYLE
from audio_agent.agent.tuning.service import SPAN_RESPONSE_BUILD
from audio_agent.agent.tuning.service import SPAN_RUN_AUDIO_TUNE_ROOT
from audio_agent.agent.tuning.service import SPAN_UPLOAD_READ
from audio_agent.agent.tuning.service import _build_agent_tune_success_out
from audio_agent.agent.tuning.service import _build_error_out
from audio_agent.agent.tuning.service import _env_int
from audio_agent.agent.tuning.service import _generate_phase1_tool_schemas
from audio_agent.agent.tuning.service import _get_phase1_system_prompt
from audio_agent.agent.tuning.service import _log_error
from audio_agent.agent.tuning.service import _log_info
from audio_agent.agent.tuning.service import _log_warning
from audio_agent.agent.tuning.service import _read_upload_bytes
from audio_agent.agent.tuning.service import _resolve_style_and_target
from audio_agent.agent.tuning.service import _run_orchestrator
from audio_agent.agent.tuning.service import (
    _validate_audio_with_phase1_constraints,
)
from audio_agent.agent.tuning.service import build_agent_tune_success_out
from audio_agent.agent.tuning.service import build_error_out
from audio_agent.agent.tuning.service import env_int
from audio_agent.agent.tuning.service import generate_phase1_tool_schemas
from audio_agent.agent.tuning.service import get_phase1_system_prompt
from audio_agent.agent.tuning.service import llm_parse_prompt
from audio_agent.agent.tuning.service import logger
from audio_agent.agent.tuning.service import make_ab_judge_result
from audio_agent.agent.tuning.service import read_upload_bytes
from audio_agent.agent.tuning.service import run_audio_tune
from audio_agent.agent.tuning.service import run_orchestrator
from audio_agent.agent.tuning.service import (
    validate_audio_with_phase1_constraints,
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
