# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/backend/routes/lifecycle.py
from __future__ import annotations

import time
import uuid
from typing import Any, Callable

from fastapi import APIRouter

from audio_agent.observability import events as obs_events
from audio_agent.api.state import _err, get_store

# lifecycle 路由：
# 承载系统生命周期与运行态相关接口（start/stop/status/logs/health）
router = APIRouter(tags=["lifecycle"])


# 函数 `_store_controller_and_state`：自动注释模板，需补充详细说明（Google 风格）。
def _store_controller_and_state():
    """
    从全局状态仓库获取 controller 与 state。

    返回值：
    - controller:
      应用控制器对象，负责 start/stop/get_logs/clear_logs 等动作。
    - state:
      运行态字典，维护 status、backend_mode 等状态字段。
    """
    store = get_store()
    return store.controller, store.state


# 函数 `_ensure_ids`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_ids(
    request_id: str | None = None, trace_id: str | None = None
) -> tuple[str, str]:
    """
    生成/规范化 request_id 与 trace_id。

    变量作用：
    - request_id:
      单次请求标识。为空时自动生成 uuid4 hex。
    - trace_id:
      链路标识。为空时复用 request_id，保证最小可追踪闭环。

    返回：
    - (req_id, trc_id)
    """
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)
    return req_id, trc_id


# 函数 `_build_trace`：自动注释模板，需补充详细说明（Google 风格）。
def _build_trace(request_id: str, trace_id: str, root_span: str) -> dict[str, str]:
    """
    构造 trace 上下文字典。

    字段作用：
    - request_id: 请求级关联 id
    - trace_id: 链路级关联 id
    - root_span: 根 span 名称（如 lifecycle.start / lifecycle.status）
    """
    return {
        "request_id": request_id,
        "trace_id": trace_id,
        "root_span": root_span,
    }


# 函数 `_trace_emit`：自动注释模板，需补充详细说明（Google 风格）。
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
    """
    发送统一 trace 事件。

    参数细化：
    - trace:
      由 _build_trace 生成，包含 request_id/trace_id/root_span。
    - span:
      当前阶段 span 名（如 lifecycle.start）。
    - stage:
      start/end/summary 等阶段标记。
    - status:
      ok/error。
    - kind:
      server/internal/service_call 等语义分类。
    - parent_span:
      父 span（当前 lifecycle 基本为空字符串）。
    - elapsed_ms:
      可选耗时（毫秒）。
    - fields:
      结构化字段（如 error 文本）。
    - io:
      输入输出摘要（in/out）。
    """
    obs_events.notify(
        obs_events.build_trace_event(
            request_id=trace["request_id"],
            trace_id=trace["trace_id"],
            source="backend.lifecycle",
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
                "component": "backend.lifecycle",
            },
        )
    )


# 函数 `_run_lifecycle_action`：自动注释模板，需补充详细说明（Google 风格）。
def _run_lifecycle_action(
    *,
    action_name: str,
    action_fn: Callable[[], Any],
    success_status: str,
) -> dict[str, Any]:
    """
    执行 start/stop 这类“会改变运行状态”的动作。

    参数作用：
    - action_name:
      动作名（"start" / "stop"），用于日志与 trace span 命名。
    - action_fn:
      真正执行动作的函数（controller.start / controller.stop）。
    - success_status:
      成功后写入 state["status"] 的目标状态值（running/stopped）。

    返回：
    - 成功：{"ok": True, "status": ..., "request_id": ..., "trace_id": ...}
    - 失败：统一 _err(...) 结构
    """
    req_id, trc_id = _ensure_ids()
    obs_events.set_trace_context(req_id, trc_id)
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
        # 清理 contextvar，避免后续请求误复用本次 trace 上下文
        obs_events.clear_trace_context()


# 函数 `_run_system_action`：自动注释模板，需补充详细说明（Google 风格）。
def _run_system_action(
    *,
    action_name: str,
    action_fn: Callable[[], Any],
    success_builder: Callable[[Any, str, str], dict[str, Any]],
) -> dict[str, Any]:
    """
    执行 logs/get/clear 这类系统辅助动作（不直接变更主 status）。

    参数作用：
    - action_name:
      动作名（用于 trace）。
    - action_fn:
      具体执行函数，返回任意结果 result。
    - success_builder:
      将 result + req_id + trc_id 组装为最终响应对象的函数。

    设计原因：
    - 避免 logs/get 和 logs/clear 的重复 try/except/trace 代码；
    - 但保持轻量，不引入复杂类抽象。
    """
    req_id, trc_id = _ensure_ids()
    obs_events.set_trace_context(req_id, trc_id)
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
        obs_events.clear_trace_context()


@router.post(
    "/api/start",
    summary="启动 Agent",
    description="启动应用生命周期（尝试打开硬件流并进入 running 状态）。",
)
# 函数 `start_agent`：自动注释模板，需补充详细说明（Google 风格）。
async def start_agent():
    """
    启动 Agent。

    流程：
    1) 取 controller
    2) 调 controller.start
    3) 成功后把状态设置为 running
    """
    controller, _ = _store_controller_and_state()
    return _run_lifecycle_action(
        action_name="start",
        action_fn=controller.start,
        success_status="running",
    )


@router.post(
    "/api/stop",
    summary="停止 Agent",
    description="停止应用生命周期（尝试关闭硬件流并进入 stopped 状态）。",
)
# 函数 `stop_agent`：自动注释模板，需补充详细说明（Google 风格）。
async def stop_agent():
    """
    停止 Agent。

    流程：
    1) 取 controller
    2) 调 controller.stop
    3) 成功后把状态设置为 stopped
    """
    controller, _ = _store_controller_and_state()
    return _run_lifecycle_action(
        action_name="stop",
        action_fn=controller.stop,
        success_status="stopped",
    )


@router.get(
    "/api/status",
    summary="读取运行状态",
    description="返回当前 Agent 状态：running / stopped / unknown。",
)
# 函数 `status`：自动注释模板，需补充详细说明（Google 风格）。
async def status():
    """
    读取当前运行状态。

    返回：
    - ok/status/request_id/trace_id
    """
    req_id, trc_id = _ensure_ids()
    obs_events.set_trace_context(req_id, trc_id)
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
        obs_events.clear_trace_context()


@router.get(
    "/api/health",
    summary="健康检查",
    description="用于探活与网关检测，返回 `ok=true` 表示服务可达。",
    tags=["system"],
)
# 函数 `health`：自动注释模板，需补充详细说明（Google 风格）。
async def health():
    """
    健康检查接口（轻量，无 trace 封装）。

    返回固定：
    - {"ok": True}
    """
    return {"ok": True}


@router.get(
    "/api/logs",
    summary="读取内存日志",
    description="读取 Application 环形缓冲中的最近日志（按时间倒序）。",
    tags=["system"],
)
# 函数 `get_logs`：自动注释模板，需补充详细说明（Google 风格）。
async def get_logs(limit: int = 200):
    """
    读取内存日志。

    参数：
    - limit:
      最多返回多少条日志（默认 200）。

    实现：
    - 若 controller 实现 get_logs，则调用之；
    - 否则返回空列表。
    """
    controller, _ = _store_controller_and_state()

    def _action():
        """执行 `_action` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        if hasattr(controller, "get_logs"):
            return controller.get_logs(limit=limit)
        return []

    def _ok(result: Any, req_id: str, trc_id: str) -> dict[str, Any]:
        """执行 `_ok` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            result (Any): 参数说明。
            req_id (Any): 参数说明。
            trc_id (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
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


@router.post(
    "/api/logs/clear",
    summary="清空内存日志",
    description="清空 Application 环形缓冲日志，不影响外部日志文件。",
    tags=["system"],
)
# 函数 `clear_logs`：自动注释模板，需补充详细说明（Google 风格）。
async def clear_logs():
    """
    清空内存日志。

    实现：
    - 若 controller 实现 clear_logs，则调用；
    - 无论是否实现，只要过程不报错都返回 ok=True。
    """
    controller, _ = _store_controller_and_state()

    def _action():
        """执行 `_action` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        if hasattr(controller, "clear_logs"):
            controller.clear_logs()
        return None

    def _ok(_result: Any, req_id: str, trc_id: str) -> dict[str, Any]:
        """执行 `_ok` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            _result (Any): 参数说明。
            req_id (Any): 参数说明。
            trc_id (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return {"ok": True, "request_id": req_id, "trace_id": trc_id}

    return _run_system_action(
        action_name="logs_clear",
        action_fn=_action,
        success_builder=_ok,
    )
