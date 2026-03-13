from fastapi.testclient import TestClient

from audio_agent.api import server as server_mod


client = TestClient(server_mod.app)


def test_decision_execute_batch_and_audit_filter():
    payload = {
        "request_id": "req-batch-1",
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
    assert "results" in data
    assert data.get("summary", {}).get("total") == 2

    r2 = client.get("/api/decision/audit", params={"request_id": "req-batch-1", "limit": 50})
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2.get("ok") is True
    assert isinstance(d2.get("logs"), list)
    assert len(d2["logs"]) >= 1


def test_decision_circuit_endpoint_exists():
    r = client.get("/api/decision/circuit")
    assert r.status_code == 200
    data = r.json()
    assert "ok" in data
    if data.get("ok"):
      assert "circuit" in data
      assert isinstance(data["circuit"], dict)
