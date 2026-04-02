import importlib


def test_api_events_reexport_observability_events():
    compat_module = importlib.import_module("audio_agent.api.events")
    canonical_module = importlib.import_module("audio_agent.observability.events")

    assert compat_module.notify is canonical_module.notify
    assert compat_module.register is canonical_module.register
    assert compat_module.get_trace_context is canonical_module.get_trace_context


def test_api_telemetry_reexport_observability_telemetry():
    compat_module = importlib.import_module("audio_agent.api.telemetry")
    canonical_module = importlib.import_module("audio_agent.observability.telemetry")

    assert compat_module.event_facade is canonical_module.event_facade
    assert compat_module.TraceSession is canonical_module.TraceSession
    assert compat_module.trace_span is canonical_module.trace_span


def test_api_ws_reexport_backend_ws_route():
    compat_module = importlib.import_module("audio_agent.api.routes.ws")
    canonical_module = importlib.import_module("audio_agent.backend.routes.ws")

    assert compat_module.router is canonical_module.router
    assert compat_module.ws_agent is canonical_module.ws_agent


def test_app_event_hub_reexport_observability_event_hub():
    compat_module = importlib.import_module("audio_agent.app.event_hub")
    canonical_module = importlib.import_module("audio_agent.observability.event_hub")

    assert compat_module.EventHub is canonical_module.EventHub
    assert compat_module.build_trace_event is canonical_module.build_trace_event
    assert compat_module.set_trace_context is canonical_module.set_trace_context
