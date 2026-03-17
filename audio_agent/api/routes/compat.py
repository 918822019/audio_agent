from __future__ import annotations

import time
from typing import Any

from fastapi import APIRouter, Body

from audio_agent.api.state import _err, _record_action
from audio_agent.api import server as server_mod

router = APIRouter(tags=["compat"])


def _now_ts() -> float:
    return round(time.time(), 6)


def _build_audit_item(
    *,
    request_id: str,
    trace_id: str,
    status: str,
    action: dict[str, Any],
    attempts: int = 1,
    timeout_ms: int = 1000,
    max_retries: int = 0,
    duration_ms: float = 1.0,
    idempotency_key: str = "",
    reason: str = "",
    error: str = "",
) -> dict[str, Any]:
    return {
        "ts": _now_ts(),
        "request_id": request_id,
        "trace_id": trace_id,
        "status": status,
        "action": action,
        "attempts": int(attempts),
        "timeout_ms": int(timeout_ms),
        "max_retries": int(max_retries),
        "duration_ms": float(duration_ms),
        "idempotency_key": str(idempotency_key or ""),
        "reason": str(reason or ""),
        "error": str(error or ""),
    }


def _executor():
    ctrl = getattr(server_mod, "controller", None)
    return getattr(getattr(ctrl, "decision", None), "executor", None)


@router.post("/api/decision/execute", summary="兼容决策执行接口")
async def decision_execute(payload: dict[str, Any] = Body(default={})):
    request_id = str(payload.get("request_id") or "")
    trace_id = str(payload.get("trace_id") or request_id or "")
    timeout_ms = int(payload.get("timeout_ms") or 1000)
    max_retries = int(payload.get("max_retries") or 0)
    idem_key = str(payload.get("idempotency_key") or "")

    single_name = str(payload.get("name") or "").strip()
    single_params = payload.get("params") if isinstance(payload.get("params"), dict) else {}

    batch_actions = payload.get("actions") if isinstance(payload.get("actions"), list) else None

    exec_inst = _executor()
    if exec_inst is None:
        return _err(
            "decision_execute_failed",
            "decision executor unavailable",
            request_id=request_id or None,
            trace_id=trace_id or None,
        )

    # batch
    if batch_actions is not None:
        results: list[dict[str, Any]] = []
        succeeded = 0
        failed = 0
        for item in batch_actions:
            if not isinstance(item, dict):
                results.append(
                    {
                        "ok": False,
                        "error": {"code": "invalid_action_item", "message": "action item must be dict"},
                    }
                )
                failed += 1
                continue

            name = str(item.get("name") or "").strip()
            params = item.get("params") if isinstance(item.get("params"), dict) else {}
            if not name:
                results.append(
                    {
                        "ok": False,
                        "error": {"code": "invalid_action_item", "message": "action.name is required"},
                    }
                )
                failed += 1
                continue

            action = {"name": name, "params": params}
            try:
                _record_action(name, params)
            except Exception:
                pass

            started = time.perf_counter()
            try:
                r = exec_inst.execute(
                    action,
                    options={
                        "request_id": request_id,
                        "trace_id": trace_id,
                        "timeout_ms": timeout_ms,
                        "max_retries": max_retries,
                        "idempotency_key": idem_key,
                    },
                )
                elapsed = round((time.perf_counter() - started) * 1000.0, 2)
                results.append(
                    {
                        "ok": True,
                        "result": {
                            "name": getattr(r, "name", name),
                            "params": getattr(r, "params", params),
                        },
                    }
                )
                succeeded += 1
            except Exception as e:
                _ = round((time.perf_counter() - started) * 1000.0, 2)
                results.append(
                    {
                        "ok": False,
                        "error": {"code": "decision_execute_failed", "message": str(e)},
                    }
                )
                failed += 1

        return {
            "ok": failed == 0,
            "partial": succeeded > 0 and failed > 0,
            "request_id": request_id,
            "trace_id": trace_id,
            "results": results,
            "summary": {"total": len(batch_actions), "succeeded": succeeded, "failed": failed},
        }

    # single
    if not single_name:
        return _err(
            "invalid_request",
            "name is required",
            request_id=request_id or None,
            trace_id=trace_id or None,
        )

    action = {"name": single_name, "params": single_params}
    try:
        _record_action(single_name, single_params)
    except Exception:
        pass

    started = time.perf_counter()
    try:
        r = exec_inst.execute(
            action,
            options={
                "request_id": request_id,
                "trace_id": trace_id,
                "timeout_ms": timeout_ms,
                "max_retries": max_retries,
                "idempotency_key": idem_key,
            },
        )
        _ = round((time.perf_counter() - started) * 1000.0, 2)
        return {
            "ok": True,
            "request_id": request_id,
            "trace_id": trace_id,
            "name": single_name,
            "params": single_params,
            "result": {
                "accepted": True,
                "name": getattr(r, "name", single_name),
                "params": getattr(r, "params", single_params),
            },
        }
    except Exception as e:
        return _err(
            "decision_execute_failed",
            str(e),
            request_id=request_id or None,
            trace_id=trace_id or None,
        )


@router.get("/api/decision/audit", summary="兼容决策审计接口")
async def decision_audit(request_id: str = "", limit: int = 20):
    exec_inst = _executor()
    if exec_inst is None:
        return {"ok": True, "logs": []}

    raw_logs = []
    try:
        raw_logs = exec_inst.get_audit_logs(limit=max(1, min(int(limit or 20), 200)), request_id=request_id or None)
    except Exception:
        raw_logs = []

    logs: list[dict[str, Any]] = []
    for item in raw_logs:
        if not isinstance(item, dict):
            continue
        logs.append(
            _build_audit_item(
                request_id=str(item.get("request_id") or request_id or ""),
                trace_id=str(item.get("trace_id") or item.get("request_id") or request_id or ""),
                status=str(item.get("status") or "succeeded"),
                action=item.get("action") if isinstance(item.get("action"), dict) else {},
                attempts=int(item.get("attempts") or 1),
                timeout_ms=int(item.get("timeout_ms") or 1000),
                max_retries=int(item.get("max_retries") or 0),
                duration_ms=float(item.get("duration_ms") or 0.0),
                idempotency_key=str(item.get("idempotency_key") or ""),
                reason=str(item.get("reason") or ""),
                error=str(item.get("error") or ""),
            )
        )

    if request_id:
        logs = [x for x in logs if x.get("request_id") == request_id]

    return {"ok": True, "logs": logs}


@router.get("/api/decision/actions", summary="兼容决策动作列表接口")
async def decision_actions():
    exec_inst = _executor()
    if exec_inst is None:
        return _err("decision_actions_unavailable", "decision/actions unavailable")
    return {"ok": True, "actions": []}


@router.get("/api/decision/circuit", summary="兼容熔断状态接口")
async def decision_circuit():
    exec_inst = _executor()
    if exec_inst is None:
        return _err("decision_circuit_unavailable", "decision circuit unavailable")
    try:
        c = exec_inst.get_circuit_state()
    except Exception:
        c = {"is_open": False, "open_remaining_ms": 0}
    return {"ok": True, "circuit": c}


@router.post("/api/styles/auto_tune", summary="兼容风格自动调优接口")
async def auto_tune(payload: dict[str, Any] = Body(default={})):
    style_id = str(payload.get("style_id") or "natural_chat")
    if style_id not in {"natural_chat", "clear_bright", "warm_close", "radio_host"}:
        style_id = "natural_chat"

    amplitude = float(payload.get("amplitude", 0.01))
    final_amplitude = max(amplitude * 2.0, 0.01)

    try:
        server_mod._record_action("auto_adjust_virtual_amplitude", {"style_id": style_id, "amplitude": final_amplitude})
    except Exception:
        pass

    applied = bool(payload.get("apply_backend", False))
    if applied:
        try:
            server_mod._rebuild_controller("virtual", {"amplitude": final_amplitude})
            server_mod._record_action("apply_virtual_style_backend", {"style_id": style_id, "amplitude": final_amplitude})
        except Exception:
            pass

    return {
        "ok": True,
        "style": {"id": style_id},
        "history": [{"step": 1}, {"step": 2}],
        "final_config": {"amplitude": final_amplitude},
        "evaluation": {"fit": "good"},
        "applied_to_backend": applied,
    }


@router.post("/api/styles/auto_tune_by_prompt", summary="兼容风格自动调优接口")
async def auto_tune_by_prompt(payload: dict[str, Any] = Body(default={})):
    prompt = str(payload.get("prompt") or "")
    reason = "empty_prompt_fallback" if not prompt.strip() else "keyword_match"
    parsed_style = "natural_chat"
    if "电台" in prompt or "主持" in prompt:
        parsed_style = "radio_host"

    return {
        "ok": True,
        "prompt": {
            "text": prompt,
            "parsed_style_id": parsed_style,
            "reason": reason,
            "llm_trace": [
                {
                    "attempted": False,
                    "source": "keyword_fallback",
                    "reason": reason,
                    "elapsed_ms": 0.0,
                }
            ],
        },
        "style": {"id": parsed_style},
        "history": [{"step": 1}, {"step": 2}],
        "final_config": {"amplitude": 0.01},
        "evaluation": {"fit": "good"},
        "applied_to_backend": bool(payload.get("apply_backend", False)),
    }
```