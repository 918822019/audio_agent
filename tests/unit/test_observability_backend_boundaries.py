# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_observability_backend_boundaries.py
import importlib


# 函数 `test_api_events_reexport_observability_events`：自动注释模板，需补充详细说明（Google 风格）。
def test_api_events_reexport_observability_events():
    compat_module = importlib.import_module("audio_agent.api.events")
    canonical_module = importlib.import_module("audio_agent.observability.events")

    assert compat_module.notify is canonical_module.notify
    assert compat_module.register is canonical_module.register
    assert compat_module.get_trace_context is canonical_module.get_trace_context


# 函数 `test_api_telemetry_reexport_observability_telemetry`：自动注释模板，需补充详细说明（Google 风格）。
def test_api_telemetry_reexport_observability_telemetry():
    compat_module = importlib.import_module("audio_agent.api.telemetry")
    canonical_module = importlib.import_module("audio_agent.observability.telemetry")

    assert compat_module.event_facade is canonical_module.event_facade
    assert compat_module.TraceSession is canonical_module.TraceSession
    assert compat_module.trace_span is canonical_module.trace_span


# 函数 `test_api_ws_reexport_backend_ws_route`：自动注释模板，需补充详细说明（Google 风格）。
def test_api_ws_reexport_backend_ws_route():
    compat_module = importlib.import_module("audio_agent.api.routes.ws")
    canonical_module = importlib.import_module("audio_agent.backend.routes.ws")

    assert compat_module.router is canonical_module.router
    assert compat_module.ws_agent is canonical_module.ws_agent


# 函数 `test_app_event_hub_reexport_observability_event_hub`：自动注释模板，需补充详细说明（Google 风格）。
def test_app_event_hub_reexport_observability_event_hub():
    compat_module = importlib.import_module("audio_agent.app.event_hub")
    canonical_module = importlib.import_module("audio_agent.observability.event_hub")

    assert compat_module.EventHub is canonical_module.EventHub
    assert compat_module.build_trace_event is canonical_module.build_trace_event
    assert compat_module.set_trace_context is canonical_module.set_trace_context
