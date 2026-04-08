# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/__init__.py
"""调优服务子模块（按职责拆分）。

推荐业务侧只使用：
- tuning_llm.run_audio_tune
- tuning_llm.make_ab_judge_result

兼容导出：
- service.run_audio_tune
- service.make_ab_judge_result
- run_agent_tune
- parse_agent_prompt
- judge_agent_ab
"""

import sys
from importlib import import_module
from typing import Any, Callable

from audio_agent.api.services.tuning.compat.service import make_ab_judge_result
from audio_agent.api.services.tuning.compat.service import run_audio_tune

audio = import_module("audio_agent.api.services.tuning.audio")
audio_processing = import_module("audio_agent.api.services.tuning.audio.processing")
compat = import_module("audio_agent.api.services.tuning.compat")
contracts = import_module("audio_agent.api.services.tuning.contracts")
result_models = import_module("audio_agent.api.services.tuning.contracts.result_models")
llm_adapter = import_module("audio_agent.llm.tuning.adapter")
prompt_parse_service = import_module("audio_agent.llm.tuning.prompt_parse")
responses = import_module("audio_agent.api.services.tuning.responses")
response_builder = import_module("audio_agent.api.services.tuning.responses.builder")
service = import_module("audio_agent.api.services.tuning.compat.service")
tool_calling = import_module("audio_agent.api.services.tuning.tools.tool_calling")
tracing = import_module("audio_agent.api.services.tuning.tracing")
instrumentation = import_module(
    "audio_agent.api.services.tuning.tracing.instrumentation"
)
judgement = import_module("audio_agent.api.services.tuning.judgement")
auto_judge = import_module("audio_agent.api.services.tuning.judgement.auto_judge")
ab_judge_service = import_module(
    "audio_agent.api.services.tuning.judgement.ab_judge_service"
)

JsonDict = dict[str, Any]
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]


def run_agent_tune(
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
    """运行agent tune。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    from audio_agent.api.services import tuning_llm

    return tuning_llm.run_audio_tune(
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
    )


def parse_agent_prompt(*, prompt: str, api_key_override: str | None = None) -> JsonDict:
    """解析agent prompt。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    from audio_agent.api.services import tuning_llm

    return tuning_llm.llm_parse_prompt(
        prompt=prompt,
        api_key_override=api_key_override,
    )


def judge_agent_ab(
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
    """执行 `judge_agent_ab` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    from audio_agent.api.services import tuning_llm

    return tuning_llm.make_ab_judge_result(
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
    )


def build_error_out(
    *, request_id: str, trace_id: str, code: str, message: str
) -> JsonDict:
    """构建error out。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    from audio_agent.api.services import tuning_llm

    return tuning_llm._build_error_out(
        request_id=request_id,
        trace_id=trace_id,
        code=code,
        message=message,
    )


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
    from audio_agent.api.services import tuning_llm

    return tuning_llm._build_agent_tune_success_out(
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
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        total_elapsed=total_elapsed,
    )


agent_api = sys.modules[__name__]
response_payload = sys.modules[__name__]
sys.modules.setdefault(__name__ + ".agent_api", agent_api)
sys.modules.setdefault(__name__ + ".response_payload", response_payload)
sys.modules.setdefault(__name__ + ".audio", audio)
sys.modules.setdefault(__name__ + ".audio_processing", audio_processing)
sys.modules.setdefault(__name__ + ".compat", compat)
sys.modules.setdefault(__name__ + ".contracts", contracts)
sys.modules.setdefault(__name__ + ".result_models", result_models)
sys.modules.setdefault(__name__ + ".llm_adapter", llm_adapter)
sys.modules.setdefault(__name__ + ".prompt_parse_service", prompt_parse_service)
sys.modules.setdefault(__name__ + ".responses", responses)
sys.modules.setdefault(__name__ + ".response_builder", response_builder)
sys.modules.setdefault(__name__ + ".service", service)
sys.modules.setdefault(__name__ + ".tool_calling", tool_calling)
sys.modules.setdefault(__name__ + ".tracing", tracing)
sys.modules.setdefault(__name__ + ".instrumentation", instrumentation)
sys.modules.setdefault(__name__ + ".judgement", judgement)
sys.modules.setdefault(__name__ + ".auto_judge", auto_judge)
sys.modules.setdefault(__name__ + ".ab_judge_service", ab_judge_service)

__all__ = [
    "run_audio_tune",
    "make_ab_judge_result",
    "run_agent_tune",
    "parse_agent_prompt",
    "judge_agent_ab",
    "build_error_out",
    "build_agent_tune_success_out",
    "agent_api",
    "response_payload",
    "audio",
    "audio_processing",
    "compat",
    "contracts",
    "result_models",
    "llm_adapter",
    "prompt_parse_service",
    "responses",
    "response_builder",
    "service",
    "tool_calling",
    "tracing",
    "instrumentation",
    "judgement",
    "auto_judge",
    "ab_judge_service",
]
