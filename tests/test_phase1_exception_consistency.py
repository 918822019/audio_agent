import time
import uuid
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


def _assert_std_event_shape(evt: dict):
    assert isinstance(evt.get("event_type"), str) and evt["event_type"]
    assert isinstance(evt.get("type"), str) and evt["type"] == evt["event_type"]
    assert isinstance(evt.get("ts"), float)
    assert isinstance(evt.get("request_id"), str) and evt["request_id"]
    assert isinstance(evt.get("trace_id"), str) and evt["trace_id"]
    assert isinstance(evt.get("source"), str) and evt["source"]
    assert isinstance(evt.get("payload"), dict)


def _recv_matching_events(
    ws,
    request_id: str,
    trace_id: str,
    *,
    timeout_sec: float = 2.5,
    max_events: int = 64,
):
    matched = []
    deadline = time.time() + timeout_sec
    while time.time() < deadline and len(matched) < max_events:
        try:
            evt = ws.receive_json(timeout=0.15)
        except Exception:
            continue
        if not isinstance(evt, dict):
            continue
        _assert_std_event_shape(evt)
        if evt.get("request_id") == request_id and evt.get("trace_id") == trace_id:
            matched.append(evt)
    return matched


def _extract_error_code(resp_json: dict) -> str | None:
    err = resp_json.get("error")
    if isinstance(err, dict):
        return err.get("code")
    return None


def test_phase1_retry_timeout_audit_ws_consistency(monkeypatch):
    client = TestClient(server_mod.app)

    decision = getattr(server_mod, "controller", None)
    executor = getattr(getattr(decision, "decision", None), "executor", None)
    assert executor is not None

    original_execute_once = executor._execute_once

    def _always_timeout(_action, timeout_ms):
        raise TimeoutError(f"action timeout: forced > {timeout_ms}ms")

    monkeypatch.setattr(executor, "_execute_once", _always_timeout)

    request_id = f"req-timeout-{uuid.uuid4().hex[:8]}"
    trace_id = f"trace-timeout-{uuid.uuid4().hex[:8]}"

    with client.websocket_connect("/ws/agent") as ws:
        r = client.post(
            "/api/decision/execute",
            json={
                "request_id": request_id,
                "trace_id": trace_id,
                "name": "timeout_action",
                "params": {"x": 1},
                "timeout_ms": 120,
                "max_retries": 1,
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body.get("ok") is False
        assert body.get("request_id") == request_id
        assert body.get("trace_id") == trace_id
        assert isinstance(body.get("error"), dict)
        assert _extract_error_code(body) == "decision_execute_failed"

        got = _recv_matching_events(
            ws,
            request_id=request_id,
            trace_id=trace_id,
            timeout_sec=2.5,
            max_events=32,
        )

        event_types = [e["event_type"] for e in got]
        assert "action_started" in event_types
        assert "action_retrying" in event_types
        assert "action_failed" in event_types

    r_audit = client.get("/api/decision/audit", params={"request_id": request_id, "limit": 20})
    assert r_audit.status_code == 200
    audit_body = r_audit.json()
    assert audit_body.get("ok") is True
    logs = audit_body.get("logs", [])
    assert len(logs) >= 1
    assert all(x.get("request_id") == request_id for x in logs)
    failed_logs = [x for x in logs if x.get("status") == "failed"]
    assert len(failed_logs) >= 1
    it = failed_logs[0]
    assert isinstance(it.get("attempts"), int) and it["attempts"] >= 1
    assert isinstance(it.get("timeout_ms"), int)
    assert isinstance(it.get("max_retries"), int)
    assert isinstance(it.get("duration_ms"), (int, float))

    monkeypatch.setattr(executor, "_execute_once", original_execute_once)


def test_phase1_circuit_open_rejected_and_audit_consistency(monkeypatch):
    client = TestClient(server_mod.app)

    decision = getattr(server_mod, "controller", None)
    executor = getattr(getattr(decision, "decision", None), "executor", None)
    assert executor is not None

    old_threshold = executor._circuit_fail_threshold
    old_open_seconds = executor._circuit_open_seconds
    old_execute_once = executor._execute_once

    executor._circuit_fail_threshold = 1
    executor._circuit_open_seconds = 5.0

    def _always_fail(_action, _timeout_ms):
        raise RuntimeError("forced_fail_for_circuit")

    monkeypatch.setattr(executor, "_execute_once", _always_fail)

    req1 = f"req-circuit-open-{uuid.uuid4().hex[:8]}"
    req2 = f"req-circuit-reject-{uuid.uuid4().hex[:8]}"

    with client.websocket_connect("/ws/agent") as ws:
        r1 = client.post(
            "/api/decision/execute",
            json={
                "request_id": req1,
                "name": "open_circuit_action",
                "params": {"x": 1},
                "max_retries": 0,
            },
        )
        assert r1.status_code == 200
        b1 = r1.json()
        assert b1.get("ok") is False
        assert b1.get("request_id") == req1
        assert isinstance(b1.get("error"), dict)

        trace1 = b1.get("trace_id") or req1
        events_req1 = _recv_matching_events(
            ws,
            request_id=req1,
            trace_id=trace1,
            timeout_sec=2.5,
            max_events=32,
        )
        event_types_1 = [e.get("event_type") for e in events_req1]
        assert "action_failed" in event_types_1
        assert "decision_circuit_open" in event_types_1

        r2 = client.post(
            "/api/decision/execute",
            json={
                "request_id": req2,
                "name": "rejected_action",
                "params": {"y": 2},
                "max_retries": 0,
            },
        )
        assert r2.status_code == 200
        b2 = r2.json()
        assert b2.get("ok") is False
        assert b2.get("request_id") == req2
        assert isinstance(b2.get("error"), dict)
        assert _extract_error_code(b2) == "decision_execute_failed"
        assert "circuit_open" in (b2["error"].get("message") or "")

    r_audit = client.get("/api/decision/audit", params={"request_id": req2, "limit": 20})
    assert r_audit.status_code == 200
    d = r_audit.json()
    assert d.get("ok") is True
    logs = d.get("logs", [])
    assert len(logs) >= 1
    rejected = [x for x in logs if x.get("status") == "rejected"]
    assert len(rejected) >= 1
    assert all(x.get("request_id") == req2 for x in rejected)

    executor._circuit_fail_threshold = old_threshold
    executor._circuit_open_seconds = old_open_seconds
    monkeypatch.setattr(executor, "_execute_once", old_execute_once)


def test_phase1_retry_event_payload_and_audit_attempts_consistent(monkeypatch):
    client = TestClient(server_mod.app)

    decision = getattr(server_mod, "controller", None)
    executor = getattr(getattr(decision, "decision", None), "executor", None)
    assert executor is not None

    original_execute_once = executor._execute_once

    def _always_fail(_action, timeout_ms):
        raise RuntimeError(f"forced_retry_fail_timeout_{timeout_ms}")

    monkeypatch.setattr(executor, "_execute_once", _always_fail)

    request_id = f"req-retry-{uuid.uuid4().hex[:8]}"
    trace_id = f"trace-retry-{uuid.uuid4().hex[:8]}"
    max_retries = 2

    with client.websocket_connect("/ws/agent") as ws:
        r = client.post(
            "/api/decision/execute",
            json={
                "request_id": request_id,
                "trace_id": trace_id,
                "name": "retry_action",
                "params": {"k": "v"},
                "timeout_ms": 111,
                "max_retries": max_retries,
            },
        )
        assert r.status_code == 200
        body = r.json()
        assert body.get("ok") is False
        assert body.get("request_id") == request_id
        assert body.get("trace_id") == trace_id
        assert isinstance(body.get("error"), dict)
        assert _extract_error_code(body) == "decision_execute_failed"

        got = _recv_matching_events(
            ws,
            request_id=request_id,
            trace_id=trace_id,
            timeout_sec=3.0,
            max_events=48,
        )
        retry_events = [e for e in got if e.get("event_type") == "action_retrying"]
        failed_events = [e for e in got if e.get("event_type") == "action_failed"]

        assert len(retry_events) == max_retries
        assert len(failed_events) == 1

        for i, evt in enumerate(retry_events, start=1):
            payload = evt.get("payload", {})
            assert payload.get("attempt") == i
            assert payload.get("max_retries") == max_retries
            assert isinstance(payload.get("error"), str) and payload["error"]

        last_failed_payload = failed_events[-1].get("payload", {})
        assert last_failed_payload.get("attempt") == max_retries + 1
        assert last_failed_payload.get("max_retries") == max_retries

    r_audit = client.get("/api/decision/audit", params={"request_id": request_id, "limit": 20})
    assert r_audit.status_code == 200
    audit_body = r_audit.json()
    assert audit_body.get("ok") is True
    logs = audit_body.get("logs", [])
    failed_logs = [x for x in logs if x.get("status") == "failed"]
    assert len(failed_logs) >= 1
    assert failed_logs[0].get("attempts") == max_retries + 1

    monkeypatch.setattr(executor, "_execute_once", original_execute_once)
