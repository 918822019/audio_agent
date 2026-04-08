# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_decision_actions_executor_extra.py
from audio_agent.judgement.actions import ActionExecutor


# 函数 `test_executor_idempotency_deduplicates_and_audit_status`：自动注释模板，需补充详细说明（Google 风格）。
def test_executor_idempotency_deduplicates_and_audit_status():
    ex = ActionExecutor(idempotency_ttl_seconds=120)
    action = {"name": "set_gain", "params": {"db": 3}}

    r1 = ex.execute(action, options={"request_id": "r1", "idempotency_key": "k1"})
    r2 = ex.execute(action, options={"request_id": "r2", "idempotency_key": "k1"})

    assert r1.name == "set_gain"
    assert r2.name == "set_gain"

    logs = ex.get_audit_logs(limit=20)
    statuses = [x.get("status") for x in logs]
    assert "succeeded" in statuses
    assert "deduplicated" in statuses


# 函数 `test_executor_circuit_open_rejects`：自动注释模板，需补充详细说明（Google 风格）。
def test_executor_circuit_open_rejects():
    ex = ActionExecutor(
        circuit_fail_threshold=1,
        circuit_open_seconds=5.0,
    )

    # monkeypatch 方式：临时替换 _execute_once 触发失败
    def _boom(_action, timeout_ms):
        raise RuntimeError(f"boom-{timeout_ms}")

    ex._execute_once = _boom  # type: ignore[attr-defined]

    try:
        ex.execute({"name": "x"}, options={"request_id": "f1", "max_retries": 0})
    except Exception:
        pass

    state = ex.get_circuit_state()
    assert state["is_open"] is True

    try:
        ex.execute({"name": "y"}, options={"request_id": "f2"})
        assert False, "circuit open should reject"
    except Exception as e:
        assert "circuit_open" in str(e)


# 函数 `test_executor_audit_filter_by_action_and_request`：自动注释模板，需补充详细说明（Google 风格）。
def test_executor_audit_filter_by_action_and_request():
    ex = ActionExecutor()
    ex.execute({"name": "a1", "params": {}}, options={"request_id": "req-a"})
    ex.execute({"name": "a2", "params": {}}, options={"request_id": "req-b"})

    logs_a1 = ex.get_audit_logs(limit=50, action_name="a1")
    assert len(logs_a1) >= 1
    assert all((x.get("action") or {}).get("name") == "a1" for x in logs_a1)

    logs_reqb = ex.get_audit_logs(limit=50, request_id="req-b")
    assert len(logs_reqb) >= 1
    assert all(x.get("request_id") == "req-b" for x in logs_reqb)
