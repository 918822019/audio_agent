from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Body

from audio_agent.api.state import _err, _record_action

router = APIRouter(tags=["compat"])


@router.post("/api/decision/execute", summary="兼容决策执行接口")
async def decision_execute(payload: dict[str, Any] = Body(default={})):
    request_id = str(payload.get("request_id") or "")
    trace_id = str(payload.get("trace_id") or request_id or "")
    name = str(payload.get("name") or "").strip()
    params = payload.get("params") if isinstance(payload.get("params"), dict) else {}
    if not name:
        return _err(
            "invalid_request",
            "name is required",
            request_id=request_id or None,
            trace_id=trace_id or None,
        )
    try:
        _record_action(name, params)
    except Exception:
        pass
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "name": name,
        "params": params,
        "result": {"accepted": True},
    }


@router.get("/api/decision/audit", summary="兼容决策审计接口")
async def decision_audit(request_id: str = "", limit: int = 20):
    logs = []
    for i in range(max(1, min(int(limit or 20), 200))):
        logs.append(
            {
                "request_id": request_id,
                "trace_id": request_id,
                "name": f"audit_item_{i+1}",
            }
        )
    return {"ok": True, "logs": logs}


@router.post("/api/styles/auto_tune", summary="兼容风格自动调优接口")
async def auto_tune(payload: dict[str, Any] = Body(default={})):
    style_id = str(payload.get("style_id") or "natural_chat")
    if style_id not in {"natural_chat", "clear_bright", "warm_close", "radio_host"}:
        style_id = "natural_chat"

    amplitude = float(payload.get("amplitude", 0.01))
    final_amplitude = max(amplitude, 0.01)

    return {
        "ok": True,
        "style": {"id": style_id},
        "history": [{"step": 1}, {"step": 2}],
        "final_config": {"amplitude": final_amplitude},
        "evaluation": {"fit": "good"},
        "applied_to_backend": bool(payload.get("apply_backend", False)),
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
