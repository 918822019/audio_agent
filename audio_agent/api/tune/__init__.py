# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/tune/__init__.py
"""Tune 包兼容别名。

`audio_agent.api.tune` 只保留策略实现文件与包级兼容导出：
- telemetry/llm 通用基础设施走更高层 canonical 模块
- DTO / response builder / llm adapter 走 services 侧 canonical 模块
- orchestrator 兼容入口收敛到包级别名，避免继续保留重复 shim 文件
"""

import sys
from importlib import import_module
from typing import Any, Callable

import audio_agent.llm as llm_api
import audio_agent.api.telemetry as telemetry
from audio_agent.domain.agent import AgentRunRequest
from audio_agent.domain.agent import AgentRuntimeDesign
from audio_agent.domain.agent import (
    run_agent_tuning as run_domain_agent_tuning,
)


handler_support = telemetry
event_facade = telemetry
trace_logging = telemetry
llm_parse_http = llm_api
llm_adapter = import_module("audio_agent.llm.tuning.adapter")
models = import_module("audio_agent.api.services.tuning.contracts.result_models")
response_builder = import_module("audio_agent.api.services.tuning.responses.builder")
tools = import_module("audio_agent.api.services.tuning.tools.agent_tools")


def run_agent_tuning(
    *,
    audio_data: Any,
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
    apply_profile_fn: Callable[[Any, dict[str, float]], Any],
    extract_features_fn: Callable[[Any, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
    emit_event_fn: Callable[..., None],
) -> dict[str, Any]:
    """运行agent tuning。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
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
    return run_domain_agent_tuning(request=request, design=design)


run_agent_tuning_with_design = run_domain_agent_tuning
orchestrator = sys.modules[__name__]

sys.modules.setdefault(__name__ + ".handler_support", telemetry)
sys.modules.setdefault(__name__ + ".event_facade", telemetry)
sys.modules.setdefault(__name__ + ".trace_logging", telemetry)
sys.modules.setdefault(__name__ + ".llm_parse_http", llm_api)
sys.modules.setdefault(__name__ + ".llm_adapter", llm_adapter)
sys.modules.setdefault(__name__ + ".models", models)
sys.modules.setdefault(__name__ + ".response_builder", response_builder)
sys.modules.setdefault(__name__ + ".tools", tools)
sys.modules.setdefault(__name__ + ".orchestrator", orchestrator)

__all__ = [
    "handler_support",
    "event_facade",
    "trace_logging",
    "llm_parse_http",
    "llm_adapter",
    "models",
    "response_builder",
    "tools",
    "run_agent_tuning",
    "run_agent_tuning_with_design",
    "orchestrator",
]
