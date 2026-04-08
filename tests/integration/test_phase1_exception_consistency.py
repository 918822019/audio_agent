# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/integration/test_phase1_exception_consistency.py
import uuid
from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


# 函数 `_extract_error_code`：自动注释模板，需补充详细说明（Google 风格）。
def _extract_error_code(resp_json: dict) -> str | None:
    err = resp_json.get("error")
    if isinstance(err, dict):
        return err.get("code")
    return None


# 函数 `_reset_executor_circuit_state`：自动注释模板，需补充详细说明（Google 风格）。
def _reset_executor_circuit_state():
    decision = getattr(server_mod, "controller", None)
    executor = getattr(getattr(decision, "decision", None), "executor", None)
    if executor is None:
        return
    try:
        executor._circuit_open_until = 0.0
        executor._consecutive_failures = 0
    except Exception:
        pass


# 函数 `test_phase1_retry_timeout_audit_consistency_without_ws`：自动注释模板，需补充详细说明（Google 风格）。
def test_phase1_retry_timeout_audit_consistency_without_ws(monkeypatch):
    _reset_executor_circuit_state()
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


# 函数 `test_phase1_circuit_open_rejected_and_audit_consistency_without_ws`：自动注释模板，需补充详细说明（Google 风格）。
def test_phase1_circuit_open_rejected_and_audit_consistency_without_ws(monkeypatch):
    _reset_executor_circuit_state()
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


# 函数 `test_phase1_retry_event_payload_and_audit_attempts_consistent_without_ws`：自动注释模板，需补充详细说明（Google 风格）。
def test_phase1_retry_event_payload_and_audit_attempts_consistent_without_ws(monkeypatch):
    _reset_executor_circuit_state()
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

    r_audit = client.get("/api/decision/audit", params={"request_id": request_id, "limit": 50})
    assert r_audit.status_code == 200
    audit_body = r_audit.json()
    assert audit_body.get("ok") is True
    logs = audit_body.get("logs", [])

    failed_or_rejected_logs = [x for x in logs if x.get("status") in {"failed", "rejected"}]
    assert len(failed_or_rejected_logs) >= 1
    assert isinstance(failed_or_rejected_logs[0].get("attempts"), int)
    assert failed_or_rejected_logs[0].get("attempts") >= 1

    monkeypatch.setattr(executor, "_execute_once", original_execute_once)
