from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


def test_decision_execute_single_returns_request_and_trace_id():
    payload = {
        "request_id": "req-single-1",
        "trace_id": "trace-single-1",
        "name": "single_action",
        "params": {"k": "v"},
    }
    r = client.post("/api/decision/execute", json=payload)
    assert r.status_code == 200
    data = r.json()

    assert data.get("ok") is True
    assert data.get("request_id") == "req-single-1"
    assert data.get("trace_id") == "trace-single-1"
    assert isinstance(data.get("result"), dict)
    assert data["result"].get("name") == "single_action"


def test_decision_execute_batch_and_audit_filter():
    payload = {
        "request_id": "req-batch-1",
        "trace_id": "trace-batch-1",
        "timeout_ms": 1200,
        "max_retries": 1,
        "actions": [
            {"name": "batch_a", "params": {"x": 1}},
            {"name": "batch_b", "params": {"x": 2}},
        ],
    }
    r = client.post("/api/decision/execute", json=payload)
    assert r.status_code == 200
    data = r.json()

    assert data.get("request_id") == "req-batch-1"
    assert data.get("trace_id") == "trace-batch-1"
    assert "results" in data
    assert data.get("summary", {}).get("total") == 2
    assert data.get("summary", {}).get("succeeded") == 2
    assert data.get("partial") is False

    r2 = client.get(
        "/api/decision/audit",
        params={"request_id": "req-batch-1", "limit": 50},
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2.get("ok") is True
    assert isinstance(d2.get("logs"), list)
    assert len(d2["logs"]) >= 2
    assert all(x.get("request_id") == "req-batch-1" for x in d2["logs"])
    # Phase1: trace_id 已贯通到审计项
    assert all(isinstance(x.get("trace_id"), str) and x.get("trace_id") for x in d2["logs"])


def test_decision_execute_idempotency_deduplicated_audit():
    payload_1 = {
        "request_id": "req-idem-1",
        "name": "idem_action",
        "params": {"x": 42},
        "idempotency_key": "idem-key-001",
    }
    payload_2 = {
        "request_id": "req-idem-2",
        "name": "idem_action",
        "params": {"x": 42},
        "idempotency_key": "idem-key-001",
    }

    r1 = client.post("/api/decision/execute", json=payload_1)
    r2 = client.post("/api/decision/execute", json=payload_2)

    assert r1.status_code == 200
    assert r2.status_code == 200
    assert r1.json().get("ok") is True
    assert r2.json().get("ok") is True

    # 查最近日志，至少应出现一次 deduplicated
    r_audit = client.get("/api/decision/audit", params={"limit": 100})
    assert r_audit.status_code == 200
    j = r_audit.json()
    assert j.get("ok") is True
    logs = j.get("logs", [])
    statuses = [x.get("status") for x in logs]
    assert "deduplicated" in statuses
    assert "succeeded" in statuses


def test_decision_circuit_endpoint_exists():
    r = client.get("/api/decision/circuit")
    assert r.status_code == 200
    data = r.json()
    assert "ok" in data
    if data.get("ok"):
        assert "circuit" in data
        assert isinstance(data["circuit"], dict)
        c = data["circuit"]
        assert "is_open" in c
        assert "open_remaining_ms" in c
