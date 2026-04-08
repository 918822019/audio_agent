# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/unit/test_decision_circuit_recovery.py
import time

from audio_agent.judgement.actions import ActionExecutor


# 函数 `test_executor_circuit_recovery_after_open_window`：自动注释模板，需补充详细说明（Google 风格）。
def test_executor_circuit_recovery_after_open_window():
    ex = ActionExecutor(
        circuit_fail_threshold=1,
        circuit_open_seconds=0.2,
        default_max_retries=0,
    )

    def _always_fail(_action, timeout_ms):
        _ = timeout_ms
        raise RuntimeError("forced_fail_for_open_circuit")

    ex._execute_once = _always_fail  # type: ignore[attr-defined]

    # 第一次失败应触发熔断打开
    try:
        ex.execute(
            {"name": "boom", "params": {}},
            options={"request_id": "req-open", "max_retries": 0},
        )
        assert False, "first call should fail"
    except Exception as e:
        assert "forced_fail_for_open_circuit" in str(e)

    state_open = ex.get_circuit_state()
    assert state_open["is_open"] is True

    # 熔断窗口内再次调用应被 rejected
    try:
        ex.execute(
            {"name": "blocked", "params": {}},
            options={"request_id": "req-reject", "max_retries": 0},
        )
        assert False, "call during open window should be rejected"
    except Exception as e:
        assert "circuit_open" in str(e)

    # 等待熔断窗口结束
    time.sleep(0.25)
    state_after_window = ex.get_circuit_state()
    assert state_after_window["is_open"] is False

    # 切换为成功执行，验证恢复后可正常执行
    def _success(action, timeout_ms):
        _ = timeout_ms
        from audio_agent.judgement.actions import Action

        return Action(action.get("name", "ok"), action.get("params", {}))

    ex._execute_once = _success  # type: ignore[attr-defined]

    result = ex.execute(
        {"name": "recovered_action", "params": {"x": 1}},
        options={"request_id": "req-recover", "max_retries": 0},
    )
    assert result.name == "recovered_action"

    logs = ex.get_audit_logs(limit=50)
    statuses = [x.get("status") for x in logs]
    assert "failed" in statuses
    assert "rejected" in statuses
    assert "succeeded" in statuses
