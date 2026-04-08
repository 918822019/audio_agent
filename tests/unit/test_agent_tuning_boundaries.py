# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_agent_tuning_boundaries.py
import importlib


# 函数 `test_tuning_llm_module_reexports_agent_tuning_service_symbols`：自动注释模板，需补充详细说明（Google 风格）。
def test_tuning_llm_module_reexports_agent_tuning_service_symbols():
    compat_module = importlib.import_module("audio_agent.api.services.tuning_llm")
    canonical_module = importlib.import_module("audio_agent.agent.tuning.service")

    assert compat_module.run_audio_tune is canonical_module.run_audio_tune
    assert compat_module.llm_parse_prompt is canonical_module.llm_parse_prompt
    assert compat_module.make_ab_judge_result is canonical_module.make_ab_judge_result
    assert compat_module._build_error_out is canonical_module._build_error_out
    assert (
        compat_module._build_agent_tune_success_out
        is canonical_module._build_agent_tune_success_out
    )


# 函数 `test_tuning_workflow_modules_reexport_agent_tuning_modules`：自动注释模板，需补充详细说明（Google 风格）。
def test_tuning_workflow_modules_reexport_agent_tuning_modules():
    compat_flow = importlib.import_module(
        "audio_agent.api.services.tuning.workflow.audio_tune_flow"
    )
    compat_runtime = importlib.import_module(
        "audio_agent.api.services.tuning.workflow.audio_tune_runtime"
    )
    compat_payloads = importlib.import_module(
        "audio_agent.api.services.tuning.workflow.payloads"
    )
    canonical_flow = importlib.import_module("audio_agent.agent.tuning.flow")
    canonical_runtime = importlib.import_module("audio_agent.agent.tuning.runtime")
    canonical_payloads = importlib.import_module("audio_agent.agent.tuning.payloads")

    assert compat_flow.run_audio_tune is canonical_flow.run_audio_tune
    assert compat_flow.AudioTuneFlowSpans is canonical_flow.AudioTuneFlowSpans
    assert compat_runtime.read_upload_bytes is canonical_runtime.read_upload_bytes
    assert compat_runtime.run_orchestrator is canonical_runtime.run_orchestrator
    assert compat_payloads.build_error_out is (canonical_payloads.build_error_out)
    assert (
        compat_payloads.build_agent_tune_success_out
        is canonical_payloads.build_agent_tune_success_out
    )
