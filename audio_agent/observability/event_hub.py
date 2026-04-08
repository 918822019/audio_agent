# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/observability/event_hub.py
from __future__ import annotations

import asyncio
import threading
import time
import uuid
from contextvars import ContextVar
from typing import Any

from fastapi import WebSocket

from audio_agent.logs import get_logger


_trace_request_id_var: ContextVar[str] = ContextVar(
    "trace_request_id",
    default="",
)
_trace_trace_id_var: ContextVar[str] = ContextVar(
    "trace_trace_id",
    default="",
)
_trace_seq_var: ContextVar[int] = ContextVar("trace_seq", default=0)

_TRACE_DEFAULT_MAX_DEPTH = 6
_TRACE_DEFAULT_MAX_ITEMS = 64
_TRACE_DEFAULT_MAX_STR = 1000


def set_trace_context(request_id: str | None, trace_id: str | None) -> None:
    """设置trace context。自动生成注释，请校验并补充。
    
    Args:
        request_id (Any): 参数说明。
        trace_id (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    _trace_request_id_var.set(str(request_id or "").strip())
    _trace_trace_id_var.set(str(trace_id or "").strip())
    _trace_seq_var.set(0)


    return _trace_request_id_var.get(), _trace_trace_id_var.get()
    """获取trace context。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """


def next_trace_seq() -> int:
    """执行 `next_trace_seq` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    seq = int(_trace_seq_var.get())
    seq += 1
    _trace_seq_var.set(seq)
    return seq


def clear_trace_context() -> None:
    """执行 `clear_trace_context` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    _trace_request_id_var.set("")
    _trace_trace_id_var.set("")
    _trace_seq_var.set(0)


def summarize_for_trace(
    value: Any,
    *,
    max_depth: int = _TRACE_DEFAULT_MAX_DEPTH,
    max_items: int = _TRACE_DEFAULT_MAX_ITEMS,
    max_str_len: int = _TRACE_DEFAULT_MAX_STR,
) -> Any:
    """执行 `summarize_for_trace` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if max_depth <= 0:
        return str(type(value).__name__)
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if len(stripped) <= max_str_len:
            return stripped
        return stripped[:max_str_len] + "…"
    if isinstance(value, bytes):
        return {"type": "bytes", "len": len(value)}
    if isinstance(value, (list, tuple)):
        items = [
            summarize_for_trace(
                item,
                max_depth=max_depth - 1,
                max_items=max_items,
                max_str_len=max_str_len,
            )
            for item in list(value)[:max_items]
        ]
        out: dict[str, Any] = {
            "type": type(value).__name__,
            "len": len(value),
            "items": items,
        }
        if len(value) > max_items:
            out["truncated"] = True
        return out
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        idx = 0
        for key, item in value.items():
            if idx >= max_items:
                out["__truncated__"] = True
                break
            out[str(key)] = summarize_for_trace(
                item,
                max_depth=max_depth - 1,
                max_items=max_items,
                max_str_len=max_str_len,
            )
            idx += 1
        return out
    return str(value)


def _stable_event_id(
    request_id: str,
    trace_id: str,
    seq: int,
    event_type: str,
) -> str:
    """执行 `_stable_event_id` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        request_id (Any): 参数说明。
        trace_id (Any): 参数说明。
        seq (Any): 参数说明。
        event_type (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return f"{request_id}:{trace_id}:{seq}:{event_type}"


def build_trace_event(
    *,
    event_type: str = "trace_span",
    request_id: str,
    trace_id: str,
    source: str,
    span: str,
    stage: str,
    status: str,
    kind: str = "internal",
    parent_span: str = "",
    elapsed_ms: float | None = None,
    fields: dict[str, Any] | None = None,
    io: dict[str, Any] | None = None,
    trace: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """构建trace event。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    payload: dict[str, Any] = {
        "span": span,
        "stage": stage,
        "status": status,
        "kind": kind,
    }
    if parent_span:
        payload["parent_span"] = parent_span
    if elapsed_ms is not None:
        payload["elapsed_ms"] = round(float(elapsed_ms), 2)
    if isinstance(fields, dict) and fields:
        payload["fields"] = fields
    if isinstance(io, dict) and io:
        payload["io"] = io

    event: dict[str, Any] = {
        "event_type": event_type,
        "request_id": str(request_id),
        "trace_id": str(trace_id),
        "source": str(source),
        "span": str(span),
        "parent_span": str(parent_span or ""),
        "stage": str(stage),
        "status": str(status),
        "kind": str(kind),
        "elapsed_ms": payload.get("elapsed_ms"),
        "io": payload.get("io", {}),
        "payload": payload,
    }
    if isinstance(trace, dict) and trace:
        event["trace"] = trace
    return event


def _coerce_event_raw(event: Any) -> dict[str, Any]:
    """执行 `_coerce_event_raw` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        event (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(event, dict):
        return dict(event)
    return {"payload": event}


def _extract_payload(raw: dict[str, Any]) -> dict[str, Any]:
    """执行 `_extract_payload` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        raw (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if "payload" in raw and isinstance(raw.get("payload"), dict):
        return raw.get("payload") or {}
    return {
        key: value
        for key, value in raw.items()
        if key
        not in {
            "event_type",
            "type",
            "ts",
            "request_id",
            "trace_id",
            "source",
            "span",
            "stage",
            "status",
            "elapsed_ms",
            "seq",
            "parent_span",
            "kind",
            "io",
            "trace",
            "event_id",
        }
    }


def _mirror_legacy_fields(
    normalized: dict[str, Any],
    payload: dict[str, Any],
) -> None:
    """执行 `_mirror_legacy_fields` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        normalized (Any): 参数说明。
        payload (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    if "action" not in normalized and isinstance(payload.get("action"), dict):
        normalized["action"] = payload.get("action")

    for key in (
        "metrics",
        "evaluation",
        "projection",
        "result",
        "route",
        "stage",
        "fit",
        "reason",
        "error",
        "span",
        "status",
        "elapsed_ms",
    ):
        if key in payload and key not in normalized:
            normalized[key] = payload[key]


def _normalize_event(event: Any) -> dict[str, Any]:
    """执行 `_normalize_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        event (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    now_ts = time.time()
    raw = _coerce_event_raw(event)

    ctx_req, ctx_trace = get_trace_context()

    event_type = raw.get("event_type") or raw.get("type") or "unknown_event"
    request_id = raw.get("request_id") or ctx_req or uuid.uuid4().hex
    trace_id = raw.get("trace_id") or ctx_trace or request_id
    source = raw.get("source") or "api"
    ts = raw.get("ts", now_ts)

    payload = _extract_payload(raw)

    io_payload = raw.get("io")
    if not isinstance(io_payload, dict):
        candidate = payload.get("io")
        io_payload = candidate if isinstance(candidate, dict) else {}

    trace_block = raw.get("trace")
    if not isinstance(trace_block, dict):
        trace_block = {}

    seq = raw.get("seq")
    if seq is None:
        seq = next_trace_seq()

    event_id = raw.get("event_id")
    if not isinstance(event_id, str) or not event_id:
        event_id = _stable_event_id(
            str(request_id),
            str(trace_id),
            int(seq),
            str(event_type),
        )

    normalized: dict[str, Any] = {
        "event_id": event_id,
        "event_type": str(event_type),
        "type": str(event_type),
        "ts": float(ts),
        "request_id": str(request_id),
        "trace_id": str(trace_id),
        "source": str(source),
        "payload": payload,
        "io": io_payload or {},
        "span": str(raw.get("span") or payload.get("span") or ""),
        "parent_span": str(raw.get("parent_span") or payload.get("parent_span") or ""),
        "stage": str(raw.get("stage") or payload.get("stage") or ""),
        "status": str(raw.get("status") or payload.get("status") or ""),
        "kind": str(raw.get("kind") or payload.get("kind") or ""),
        "seq": int(seq),
        "elapsed_ms": payload.get("elapsed_ms", raw.get("elapsed_ms")),
        "trace": {
            "seq": int(seq),
            "ts_ms": int(float(ts) * 1000),
            "root_span": str(trace_block.get("root_span") or ""),
            "depth": int(trace_block.get("depth", 0) or 0),
            "component": str(trace_block.get("component") or source),
        },
    }

    _mirror_legacy_fields(normalized, payload)
    return normalized


    def __init__(self) -> None:
    """执行 `EventHub` 相关逻辑。自动生成注释，请校验并补充。
    """
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self._connections: set[WebSocket] = set()
        self._lock = threading.RLock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._logger = get_logger("audio_agent.observability.event_hub")

    async def register(self, ws: WebSocket) -> None:
        """执行 `register` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            ws (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        with self._lock:
            self._connections.add(ws)
        try:
            self._loop = asyncio.get_running_loop()
        except Exception:
            pass

    async def unregister(self, ws: WebSocket) -> None:
        """执行 `unregister` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            ws (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        with self._lock:
            self._connections.discard(ws)
            if not self._connections:
                self._loop = None

    async def broadcast(self, event: Any) -> None:
        """执行 `broadcast` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            event (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        normalized = _normalize_event(event)

        with self._lock:
            connections = list(self._connections)

        dead: list[WebSocket] = []
        for ws in connections:
            try:
                await ws.send_json(normalized)
            except Exception:
                dead.append(ws)

        if dead:
            with self._lock:
                for ws in dead:
                    self._connections.discard(ws)

    def notify(self, event: Any) -> None:
        """执行 `notify` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            event (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        normalized = _normalize_event(event)

        payload_obj = normalized.get("payload") or {}
        io_obj = normalized.get("io") or {}
        trace_obj = normalized.get("trace") or {}

        payload_summary = summarize_for_trace(payload_obj)
        io_summary = summarize_for_trace(io_obj)

        self._logger.info(
            "trace_event event_id=%s event_type=%s span=%s parent_span=%s "
            "stage=%s status=%s kind=%s seq=%s elapsed_ms=%s source=%s ts=%s "
            "trace_root=%s trace_depth=%s trace_component=%s request_id=%s "
            "trace_id=%s io=%s payload=%s",
            normalized.get("event_id"),
            normalized.get("event_type"),
            normalized.get("span") or "-",
            normalized.get("parent_span") or "-",
            normalized.get("stage") or "-",
            normalized.get("status") or "-",
            normalized.get("kind") or "-",
            (normalized.get("seq") if normalized.get("seq") is not None else "-"),
            normalized.get("elapsed_ms"),
            normalized.get("source") or "-",
            normalized.get("ts"),
            trace_obj.get("root_span") or "-",
            trace_obj.get("depth"),
            trace_obj.get("component") or "-",
            normalized.get("request_id"),
            normalized.get("trace_id"),
            io_summary,
            payload_summary,
            extra={
                "request_id": normalized.get("request_id"),
                "trace_id": normalized.get("trace_id"),
            },
        )

        self._logger.info(
            "trace_event_detail event_id=%s payload_fields=%s io_fields=%s "
            "payload_raw=%s io_raw=%s trace_raw=%s",
            normalized.get("event_id"),
            list(payload_obj.keys()) if isinstance(payload_obj, dict) else [],
            list(io_obj.keys()) if isinstance(io_obj, dict) else [],
            payload_obj,
            io_obj,
            trace_obj,
            extra={
                "request_id": normalized.get("request_id"),
                "trace_id": normalized.get("trace_id"),
            },
        )

        if self._try_notify_on_registered_loop(normalized):
            return
        if self._try_notify_on_current_loop(normalized):
            return
        self._notify_via_background_thread(normalized)

    def _try_notify_on_registered_loop(self, event: Any) -> bool:
        """执行 `_try_notify_on_registered_loop` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            event (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        if self._loop is None or not self._loop.is_running():
            return False
        try:
            future = asyncio.run_coroutine_threadsafe(
                self.broadcast(event),
                self._loop,
            )
            try:
                future.result(timeout=0.5)
            except Exception:
                pass
            return True
        except Exception:
            return False

    def _try_notify_on_current_loop(self, event: Any) -> bool:
        """执行 `_try_notify_on_current_loop` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            event (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        try:
            loop = asyncio.get_running_loop()
        except Exception:
            return False

        task = loop.create_task(self.broadcast(event))

        def _swallow_task_error(created_task: asyncio.Task[Any]) -> None:
            """执行 `_swallow_task_error` 相关逻辑。自动生成注释，请校验并补充。
            
            Args:
                created_task (Any): 参数说明。
            
            Returns:
                None: 无返回值。
            """
            try:
                created_task.result()
            except Exception:
                pass

        task.add_done_callback(_swallow_task_error)

        if not task.done():
            try:
                loop.call_soon_threadsafe(lambda: None)
            except Exception:
                pass
        return True

    def _notify_via_background_thread(self, event: Any) -> None:
        """执行 `_notify_via_background_thread` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            event (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        def _run_in_thread() -> None:
            """执行 `_run_in_thread` 相关逻辑。自动生成注释，请校验并补充。
            
            Returns:
                None: 无返回值。
            """
            try:
                asyncio.run(self.broadcast(event))
            except Exception:
                pass

        try:
            worker = threading.Thread(target=_run_in_thread, daemon=True)
            worker.start()
            worker.join(timeout=0.5)
        except Exception:
            pass


__all__ = [
    "EventHub",
    "build_trace_event",
    "clear_trace_context",
    "get_trace_context",
    "next_trace_seq",
    "set_trace_context",
    "summarize_for_trace",
]
