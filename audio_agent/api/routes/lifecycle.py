from __future__ import annotations

import time
import uuid
from typing import Any, Callable

from fastapi import APIRouter

from audio_agent.api import events as api_events
from audio_agent.api.state import _err, get_store

router = APIRouter(tags=["lifecycle"])


def _store_controller_and_state():
    store = get_store()
    return store.controller, store.state


def _ensure_ids(request_id: str | None = None, trace_id: str | None = None) -> tuple[str, str]:
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)
    return req_id, trc_id


def _build_trace(request_id: str, trace_id: str, root_span: str) -> dict[str, str]:
    return {"request_id": request_id, "trace_id": trace_id, "root_span": root_span}


def _trace_emit(
    *,
    trace: dict[str, str],
    span: str,
    stage: str,
    status: str,
    kind: str = "internal",
    parent_span: str = "",
    elapsed_ms: float | None = None,
    fields: dict[str, Any] | None = None,
    io: dict[str, Any] | None = None,
) -> None:
    api_events.notify(
        api_events.build_trace_event(
            request_id=trace["request_id"],
            trace_id=trace["trace_id"],
            source="api.lifecycle",
            span=span,
            parent_span=parent_span,
            stage=stage,
            status=status,
            kind=kind,
            elapsed_ms=elapsed_ms,
            fields=fields,
            io=io,
            trace={
                "root_span": trace["root_span"],
                "depth": 0 if not parent_span else 1,
                "component": "api.lifecycle",
            },
        )
    )


def _run_lifecycle_action(
    *,
    action_name: str,
    action_fn: Callable[[], Any],
    success_status: str,
) -> dict[str, Any]:
    req_id, trc_id = _ensure_ids()
    api_events.set_trace_context(req_id, trc_id)
    trace = _build_trace(req_id, trc_id, f"lifecycle.{action_name}")
    started = time.perf_counter()

    _, state = _store_controller_and_state()

    _trace_emit(
        trace=trace,
        span=f"lifecycle.{action_name}",
        stage="start",
        status="ok",
        kind="server",
        io={
            "in": {
                "action": action_name,
                "current_status": str(state.get("status", "unknown")),
            }
        },
    )

    try:
        action_fn()
        state["status"] = success_status
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)

        out = {
            "ok": True,
            "status": success_status,
            "request_id": req_id,
            "trace_id": trc_id,
        }

        _trace_emit(
            trace=trace,
            span=f"lifecycle.{action_name}",
            stage="end",
            status="ok",
            kind="server",
            elapsed_ms=elapsed_ms,
            io={"out": {"ok": True, "status": success_status}},
        )
        return out
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        _trace_emit(
            trace=trace,
            span=f"lifecycle.{action_name}",
            stage="end",
            status="error",
            kind="server",
            elapsed_ms=elapsed_ms,
            fields={"error": str(e)},
            io={"out": {"ok": False, "error": str(e)}},
        )
        return _err(
            "lifecycle_action_failed",
            f"{action_name}_failed: {e}",
            request_id=req_id,
            trace_id=trc_id,
        )
    finally:
        api_events.clear_trace_context()


def _run_system_action(
    *,
    action_name: str,
    action_fn: Callable[[], Any],
    success_builder: Callable[[Any, str, str], dict[str, Any]],
) -> dict[str, Any]:
    req_id, trc_id = _ensure_ids()
    api_events.set_trace_context(req_id, trc_id)
    trace = _build_trace(req_id, trc_id, f"lifecycle.{action_name}")
    started = time.perf_counter()

    _trace_emit(
        trace=trace,
        span=f"lifecycle.{action_name}",
        stage="start",
        status="ok",
        kind="server",
        io={"in": {"action": action_name}},
    )

    try:
        result = action_fn()
        out = success_builder(result, req_id, trc_id)

        _trace_emit(
            trace=trace,
            span=f"lifecycle.{action_name}",
            stage="end",
            status="ok",
            kind="server",
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            io={"out": {"ok": True, "action": action_name}},
        )
        return out
    except Exception as e:
        _trace_emit(
            trace=trace,
            span=f"lifecycle.{action_name}",
            stage="end",
            status="error",
            kind="server",
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            fields={"error": str(e)},
            io={"out": {"ok": False, "error": str(e)}},
        )
        return _err(
            f"{action_name}_failed",
            str(e),
            request_id=req_id,
            trace_id=trc_id,
        )
    finally:
        api_events.clear_trace_context()


@router.post("/api/start", summary="启动 Agent", description="启动应用生命周期（尝试打开硬件流并进入 running 状态）。")
async def start_agent():
    controller, _ = _store_controller_and_state()
    return _run_lifecycle_action(
        action_name="start",
        action_fn=controller.start,
        success_status="running",
    )


@router.post("/api/stop", summary="停止 Agent", description="停止应用生命周期（尝试关闭硬件流并进入 stopped 状态）。")
async def stop_agent():
    controller, _ = _store_controller_and_state()
    return _run_lifecycle_action(
        action_name="stop",
        action_fn=controller.stop,
        success_status="stopped",
    )


@router.get("/api/status", summary="读取运行状态", description="返回当前 Agent 状态：running / stopped / unknown。")
async def status():
    req_id, trc_id = _ensure_ids()
    api_events.set_trace_context(req_id, trc_id)
    trace = _build_trace(req_id, trc_id, "lifecycle.status")
    started = time.perf_counter()

    _, state = _store_controller_and_state()
    current_status = str(state.get("status", "unknown"))

    try:
        _trace_emit(
            trace=trace,
            span="lifecycle.status",
            stage="start",
            status="ok",
            kind="server",
            io={"in": {"action": "status"}},
        )
        out = {
            "ok": True,
            "status": current_status,
            "request_id": req_id,
            "trace_id": trc_id,
        }
        _trace_emit(
            trace=trace,
            span="lifecycle.status",
            stage="end",
            status="ok",
            kind="server",
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            io={"out": {"ok": True, "status": current_status}},
        )
        return out
    finally:
        api_events.clear_trace_context()


@router.get("/api/health", summary="健康检查", description="用于探活与网关检测，返回 `ok=true` 表示服务可达。", tags=["system"])
async def health():
    return {"ok": True}


@router.get("/api/logs", summary="读取内存日志", description="读取 Application 环形缓冲中的最近日志（按时间倒序）。", tags=["system"])
async def get_logs(limit: int = 200):
    controller, _ = _store_controller_and_state()

    def _action():
        return controller.get_logs(limit=limit) if hasattr(controller, "get_logs") else []

    def _ok(result: Any, req_id: str, trc_id: str) -> dict[str, Any]:
        return {
            "ok": True,
            "logs": result if isinstance(result, list) else [],
            "request_id": req_id,
            "trace_id": trc_id,
        }

    return _run_system_action(
        action_name="logs_get",
        action_fn=_action,
        success_builder=_ok,
    )


@router.post("/api/logs/clear", summary="清空内存日志", description="清空 Application 环形缓冲日志，不影响外部日志文件。", tags=["system"])
async def clear_logs():
    controller, _ = _store_controller_and_state()

    def _action():
        if hasattr(controller, "clear_logs"):
            controller.clear_logs()
        return None

    def _ok(_result: Any, req_id: str, trc_id: str) -> dict[str, Any]:
        return {"ok": True, "request_id": req_id, "trace_id": trc_id}

    return _run_system_action(
        action_name="logs_clear",
        action_fn=_action,
        success_builder=_ok,
    )
