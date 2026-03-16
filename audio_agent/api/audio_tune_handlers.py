from __future__ import annotations

import logging
import time
import traceback
import uuid
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any

from fastapi import UploadFile

from audio_agent.api import events as api_events
from audio_agent.api.services import tuning_service as tune_service
from audio_agent.api.services.error_utils import build_error, normalize_error_code

# 模块级 logger：
# - 名称用于日志分流与过滤（可在 logging 配置中按 name 做级别控制）
# - 所有函数默认复用该 logger，避免到处重复创建
logger = logging.getLogger("audio_agent.api.audio_tune")


@dataclass
class TuneQueryContext:
    """
    请求上下文对象（仅用于当前 /audio/tune 请求生命周期）。

    字段逐项说明（变量级别）：
    - req_id:
      请求 ID。用于关联日志、trace、event。
    - trc_id:
      链路 ID。通常与 req_id 相同，也可由上游传入独立值。
    - requested_mode:
      客户端原始 mode 参数（保留原值用于排错与统计）。
    - resolved_mode:
      服务端实际执行 mode（当前实现统一归一化为 "agent"）。
    - llm_enabled:
      解析 use_llm 后的布尔值，供后续流程判断。
    - prompt_text:
      原始 prompt 文本（保留完整，便于服务层继续裁剪/解析）。
    - prompt_empty:
      prompt 是否为空白（strip 后长度为 0）。
    - endpoint_started:
      endpoint 入口时间戳（perf_counter），用于总耗时计算。
    - io_in:
      入口输入摘要，用于 trace start 的 io.in。
    """
    req_id: str
    trc_id: str
    requested_mode: str
    resolved_mode: str
    llm_enabled: bool
    prompt_text: str
    prompt_empty: bool
    endpoint_started: float
    io_in: dict[str, Any]


class _TraceSession:
    """
    轻量 trace 发射器。

    设计目标：
    - 不引入复杂对象树；
    - 在 handler 层集中封装一次 build_trace_event 参数拼装；
    - 调用点仍保留显式 span/stage，便于 grep 与追踪。
    """

    def __init__(self, request_id: str, trace_id: str, root_span: str):
        # request_id: 事件所属请求
        self.request_id = request_id
        # trace_id: 事件所属链路
        self.trace_id = trace_id
        # root_span: 当前 handler 主根节点（如 audio_tune_endpoint）
        self.root_span = root_span

    def emit(
        self,
        *,
        span: str,
        stage: str,
        status: str,
        kind: str = "internal",
        parent_span: str | None = None,
        elapsed_ms: float | None = None,
        fields: dict[str, Any] | None = None,
        io: dict[str, Any] | None = None,
    ) -> None:
        """
        发射一条 trace 事件。

        关键参数：
        - span:
          当前节点名（必须稳定，便于前端分组与统计）。
        - stage:
          常用值 start/end/summary。
        - status:
          常用值 ok/error。
        - kind:
          语义分类（server/service_call/internal/summary...）。
        - parent_span:
          父节点名；为空表示根节点。
        - elapsed_ms:
          可选耗时（通常在 end 阶段填写）。
        - fields:
          附加结构化字段（例如 error 字符串）。
        - io:
          可选输入输出摘要（io.in/io.out）。
        """
        api_events.notify(
            api_events.build_trace_event(
                request_id=self.request_id,
                trace_id=self.trace_id,
                source="api.audio_tune",
                span=span,
                parent_span=parent_span or "",
                stage=stage,
                status=status,
                kind=kind,
                elapsed_ms=elapsed_ms,
                fields=fields,
                io=io,
                trace={
                    "root_span": self.root_span,
                    "depth": 0 if not parent_span else 1,
                    "component": "api.audio_tune",
                },
            )
        )


def _log_info(msg: str, *args: Any, request_id: str | None = None, trace_id: str | None = None):
    """
    统一 info 日志入口，自动补 request_id/trace_id 到 extra。
    """
    logger.info(msg, *args, extra={"request_id": request_id or "-", "trace_id": trace_id or "-"})


def _log_exception(msg: str, *args: Any, request_id: str | None = None, trace_id: str | None = None):
    """
    统一 exception 日志入口，保留 traceback 并补链路上下文。
    """
    logger.exception(msg, *args, extra={"request_id": request_id or "-", "trace_id": trace_id or "-"})


@contextmanager
def _trace_span(
    request_id: str,
    trace_id: str,
    span: str,
    trace: _TraceSession | None = None,
    parent_span: str | None = None,
    kind: str = "internal",
    io_in: dict[str, Any] | None = None,
    **fields: Any,
):
    """
    span 级上下文管理器：自动发 start/end/error trace，并记录日志。

    参数说明（变量级）：
    - request_id/trace_id:
      当前 span 所属链路标识。
    - span:
      span 名称。
    - trace:
      _TraceSession 实例。可为 None（只打日志，不发 trace）。
    - parent_span:
      父 span 名。
    - kind:
      span 类型。
    - io_in:
      输入摘要，会作为 io.in 发出。
    - **fields:
      附加结构化字段（自动去掉 None 值）。
    """
    started = time.perf_counter()
    # safe_fields：去除 None，避免 trace payload 出现无意义键
    safe_fields = {k: v for k, v in fields.items() if v is not None}

    _log_info(
        "trace_start span=%s fields=%s io_in=%s",
        span,
        safe_fields,
        api_events.summarize_for_trace(io_in or {}),
        request_id=request_id,
        trace_id=trace_id,
    )

    if trace is not None:
        trace.emit(
            span=span,
            stage="start",
            status="ok",
            kind=kind,
            parent_span=parent_span,
            fields=safe_fields,
            io={"in": api_events.summarize_for_trace(io_in or {})},
        )

    try:
        yield
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        _log_info("trace_end span=%s elapsed_ms=%s", span, elapsed_ms, request_id=request_id, trace_id=trace_id)

        if trace is not None:
            trace.emit(
                span=span,
                stage="end",
                status="ok",
                kind=kind,
                parent_span=parent_span,
                elapsed_ms=elapsed_ms,
            )
    except Exception as e:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        _log_exception(
            "trace_error span=%s elapsed_ms=%s error=%s",
            span,
            elapsed_ms,
            str(e),
            request_id=request_id,
            trace_id=trace_id,
        )
        if trace is not None:
            trace.emit(
                span=span,
                stage="end",
                status="error",
                kind=kind,
                parent_span=parent_span,
                elapsed_ms=elapsed_ms,
                fields={"error": str(e)},
            )
        raise


def _notify_event(event: dict[str, Any]) -> None:
    """
    安全发送事件：任何异常都吞掉，避免影响主流程返回。
    """
    try:
        api_events.notify(event)
    except Exception:
        pass


def _noop_notify(_event: dict):
    """
    占位通知函数（用于把某些 service 的 notify_fn 置空）。
    """
    return None


def _parse_bool(v: Any, default: bool = False) -> bool:
    """
    将多种输入格式转换为布尔值。

    支持：
    - bool 直接返回；
    - 字符串 true/false/on/off/yes/no/1/0（大小写不敏感）；
    - None 或无法识别时返回 default。
    """
    if isinstance(v, bool):
        return v
    if v is None:
        return default
    s = str(v).strip().lower()
    if s in {"1", "true", "yes", "y", "on"}:
        return True
    if s in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _normalize_mode(_incoming_mode: str | None) -> str:
    """
    mode 归一化入口。

    当前策略：
    - 无论输入是什么，一律返回 "agent"（保持兼容字段但固定执行模式）。
    """
    return "agent"


def _build_query_context(
    *,
    file: UploadFile,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
) -> TuneQueryContext:
    """
    构建 TuneQueryContext。

    变量生成细节：
    - req_id:
      优先使用外部 request_id，否则自动生成 uuid4 hex。
    - trc_id:
      优先使用外部 trace_id，否则退化为 req_id。
    - requested_mode:
      客户端原值保留。
    - resolved_mode:
      归一化后的执行模式。
    - llm_enabled:
      use_llm 的布尔解析结果。
    - prompt_text:
      prompt 原文。
    - prompt_empty:
      strip 后是否为空。
    - io_in:
      trace 输入摘要（包含文件名、参数预览等）。
    """
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)
    requested_mode = str(mode or "agent")
    resolved_mode = _normalize_mode(mode)
    llm_enabled = _parse_bool(use_llm, True)
    prompt_text = str(prompt or "")

    return TuneQueryContext(
        req_id=req_id,
        trc_id=trc_id,
        requested_mode=requested_mode,
        resolved_mode=resolved_mode,
        llm_enabled=llm_enabled,
        prompt_text=prompt_text,
        prompt_empty=len(prompt_text.strip()) == 0,
        endpoint_started=time.perf_counter(),
        io_in={
            "endpoint": "/audio/tune",
            "filename": getattr(file, "filename", "<unknown>"),
            "mode": mode,
            "max_steps": max_steps,
            "min_step_ms": min_step_ms,
            "prompt_len": len(prompt_text),
            "prompt_text_preview": prompt_text[:200],
            "use_llm": use_llm,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
    )


def _emit_tune_chain_summary(*, req_id: str, trc_id: str, payload: dict[str, Any]) -> None:
    """
    发送 tune_chain_summary 汇总事件。
    """
    _notify_event(
        {
            "event_type": "tune_chain_summary",
            "request_id": req_id,
            "trace_id": trc_id,
            "source": "api.audio_tune",
            "payload": payload,
        }
    )


def _build_tune_success_summary_payload(*, q: TuneQueryContext, out: dict[str, Any]) -> dict[str, Any]:
    """
    构建成功汇总 payload。

    说明：
    - q: 请求上下文（入参与入口时间等）
    - out: service 返回对象
    """
    agent_debug = out.get("agent_debug") if isinstance(out.get("agent_debug"), dict) else {}
    evaluation = out.get("evaluation") if isinstance(out.get("evaluation"), dict) else {}

    return {
        "ok": True,
        "endpoint": "/audio/tune",
        "requested_mode": q.requested_mode,
        "resolved_mode": q.resolved_mode,
        "service_ok": True,
        "steps": len(out.get("history") or []),
        "actions": len(out.get("actions") or []),
        "fit": evaluation.get("fit"),
        "stop_reason": out.get("stop_reason"),
        "best_step": out.get("best_step"),
        "best_score": out.get("best_score"),
        "llm_invalid_count": agent_debug.get("llm_invalid_count"),
        "forced_numeric_count": agent_debug.get("forced_numeric_count"),
        "total_elapsed_ms": round((time.perf_counter() - q.endpoint_started) * 1000.0, 2),
    }


def _build_tune_error_summary_payload(
    *,
    q: TuneQueryContext,
    out: dict[str, Any] | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """
    构建失败汇总 payload。

    两类来源：
    - service 已返回结构化错误（out.get("ok") is False）
    - handler try/except 捕获的异常（error 字符串）
    """
    payload = {
        "ok": False,
        "endpoint": "/audio/tune",
        "requested_mode": q.requested_mode,
        "resolved_mode": q.resolved_mode,
        "service_ok": False,
        "total_elapsed_ms": round((time.perf_counter() - q.endpoint_started) * 1000.0, 2),
    }

    if isinstance(out, dict):
        err_obj = out.get("error") or {}
        code = err_obj.get("code") if isinstance(err_obj, dict) else None
        payload.update(
            {
                "error": api_events.summarize_for_trace(err_obj),
                "error_code": normalize_error_code(code),
                "steps": len(out.get("history") or []),
                "actions": len(out.get("actions") or []),
                "stop_reason": out.get("stop_reason"),
            }
        )

    if error is not None:
        payload["error"] = error
        payload["error_code"] = normalize_error_code("audio_tune_failed")

    return payload


def _emit_tune_final_summary_trace(*, trace: _TraceSession, out: dict[str, Any]) -> None:
    """
    发送 endpoint summary trace（成功分支）。
    """
    trace.emit(
        span="audio_tune_endpoint",
        parent_span="",
        stage="summary",
        status="ok",
        kind="summary",
        fields={
            "ok": bool(out.get("ok")),
            "steps": len(out.get("history") or []),
            "actions": len(out.get("actions") or []),
            "mode": out.get("mode"),
        },
        io={
            "out": {
                "ok": bool(out.get("ok")),
                "mode": out.get("mode"),
                "history_len": len(out.get("history") or []),
                "actions_len": len(out.get("actions") or []),
                "history_head": api_events.summarize_for_trace((out.get("history") or [])[:3]),
                "actions_head": api_events.summarize_for_trace((out.get("actions") or [])[:3]),
                "features": api_events.summarize_for_trace(out.get("features") or {}),
                "evaluation": api_events.summarize_for_trace(out.get("evaluation") or {}),
                "tuning_profile": api_events.summarize_for_trace(out.get("tuning_profile") or {}),
                "auto_judge": api_events.summarize_for_trace(out.get("auto_judge") or {}),
                "has_audio_base64": isinstance(out.get("audio_base64"), str),
                "audio_base64_len": len(out.get("audio_base64") or ""),
            }
        },
    )


def _run_tune_service(
    *,
    q: TuneQueryContext,
    file: UploadFile,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
) -> dict[str, Any]:
    """
    调用 tuning_service.run_audio_tune（单独抽出便于测试/替换）。
    """
    return tune_service.run_audio_tune(
        upload_file=file,
        mode=q.resolved_mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=q.req_id,
        trace_id=q.trc_id,
        logger=logger,
    )


def _handle_tune_success(*, q: TuneQueryContext, trace: _TraceSession, out: dict[str, Any]) -> dict[str, Any]:
    """
    成功分支收尾：
    1) 打 summary 日志
    2) 发 summary trace
    3) 发 chain summary 事件
    """
    _log_info(
        "trace_summary endpoint=audio_tune_endpoint ok=%s steps=%s actions=%s output=%s",
        bool(out.get("ok")),
        len(out.get("history") or []),
        len(out.get("actions") or []),
        api_events.summarize_for_trace(
            {
                "mode": out.get("mode"),
                "request": out.get("request"),
                "evaluation": out.get("evaluation"),
                "auto_judge": out.get("auto_judge"),
                "history_head": (out.get("history") or [])[:2],
                "actions_head": (out.get("actions") or [])[:2],
            }
        ),
        request_id=q.req_id,
        trace_id=q.trc_id,
    )

    _emit_tune_final_summary_trace(trace=trace, out=out)
    _emit_tune_chain_summary(
        req_id=q.req_id,
        trc_id=q.trc_id,
        payload=_build_tune_success_summary_payload(q=q, out=out),
    )
    return out


def _handle_tune_service_error(*, q: TuneQueryContext, trace: _TraceSession, out: dict[str, Any]) -> dict[str, Any]:
    """
    service 返回 ok=False 的分支收尾。
    """
    _log_info(
        "trace_summary endpoint=audio_tune_endpoint service_failed error=%s",
        api_events.summarize_for_trace(out.get("error") or {}),
        request_id=q.req_id,
        trace_id=q.trc_id,
    )

    trace.emit(
        span="audio_tune_endpoint",
        parent_span="",
        stage="summary",
        status="error",
        kind="summary",
        io={"out": api_events.summarize_for_trace(out)},
    )

    _emit_tune_chain_summary(
        req_id=q.req_id,
        trc_id=q.trc_id,
        payload=_build_tune_error_summary_payload(q=q, out=out),
    )
    return out


def _handle_tune_exception(*, q: TuneQueryContext, trace: _TraceSession, err: Exception) -> dict[str, Any]:
    """
    handler 捕获到未预期异常时的统一错误出口。
    """
    tb = traceback.format_exc()
    _log_info("audio_tune_failed_with_traceback\n%s", tb, request_id=q.req_id, trace_id=q.trc_id)

    trace.emit(
        span="audio_tune_endpoint",
        parent_span="",
        stage="summary",
        status="error",
        kind="summary",
        fields={"error": str(err)},
        io={"out": {"ok": False, "error": str(err)}},
    )

    _emit_tune_chain_summary(
        req_id=q.req_id,
        trc_id=q.trc_id,
        payload=_build_tune_error_summary_payload(q=q, error=str(err)),
    )

    return build_error(code="audio_tune_failed", message=str(err), request_id=q.req_id, trace_id=q.trc_id)


def handle_audio_tune_endpoint(
    *,
    file: UploadFile,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
):
    """
    /audio/tune endpoint 主处理函数（同步）。

    主流程：
    1) 构建请求上下文 q
    2) 设置 trace context
    3) 发 endpoint 根 span
    4) 调 service.run_audio_tune 子 span
    5) 按 success/service_error/exception 收尾
    6) finally 清理 trace context
    """
    q = _build_query_context(
        file=file,
        mode=mode,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        prompt=prompt,
        use_llm=use_llm,
        llm_api_key=llm_api_key,
        request_id=request_id,
        trace_id=trace_id,
    )

    api_events.set_trace_context(q.req_id, q.trc_id)
    trace = _TraceSession(q.req_id, q.trc_id, "audio_tune_endpoint")

    with _trace_span(
        q.req_id,
        q.trc_id,
        "audio_tune_endpoint",
        trace=trace,
        parent_span="",
        kind="server",
        io_in=q.io_in,
        filename=getattr(file, "filename", "<unknown>"),
        mode=mode,
    ):
        try:
            with _trace_span(
                q.req_id,
                q.trc_id,
                "service.run_audio_tune",
                trace=trace,
                parent_span="audio_tune_endpoint",
                kind="service_call",
                io_in={
                    "requested_mode": q.requested_mode,
                    "resolved_mode": q.resolved_mode,
                    "llm_enabled": q.llm_enabled,
                    "prompt_empty": q.prompt_empty,
                    "prompt_preview": q.prompt_text[:200],
                },
                resolved_mode=q.resolved_mode,
                llm_enabled=q.llm_enabled,
            ):
                out = _run_tune_service(
                    q=q,
                    file=file,
                    max_steps=max_steps,
                    min_step_ms=min_step_ms,
                    prompt=prompt,
                    use_llm=use_llm,
                    llm_api_key=llm_api_key,
                )

            if out.get("ok") is False:
                return _handle_tune_service_error(q=q, trace=trace, out=out)

            return _handle_tune_success(q=q, trace=trace, out=out)
        except Exception as e:
            return _handle_tune_exception(q=q, trace=trace, err=e)
        finally:
            api_events.clear_trace_context()


async def handle_audio_ab_judge_endpoint(
    *,
    before_file: UploadFile,
    after_file: UploadFile,
    prompt: str,
    mime_type: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
):
    """
    /audio/ab_judge endpoint 主处理函数（异步）。

    主流程：
    1) 规范 request_id / trace_id
    2) 根 span 记录输入摘要
    3) 读取 before/after 文件字节
    4) 调 service.make_ab_judge_result
    5) 输出 summary trace
    6) 异常分支统一 build_error
    """
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)

    api_events.set_trace_context(req_id, trc_id)
    trace = _TraceSession(req_id, trc_id, "audio_ab_judge_endpoint")

    with _trace_span(
        req_id,
        trc_id,
        "audio_ab_judge_endpoint",
        trace=trace,
        parent_span="",
        kind="server",
        io_in={
            "endpoint": "/audio/ab_judge",
            "before_filename": getattr(before_file, "filename", "<unknown>"),
            "after_filename": getattr(after_file, "filename", "<unknown>"),
            "prompt_len": len(str(prompt or "")),
            "prompt_preview": str(prompt or "")[:200],
            "mime_type": mime_type,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
        before_filename=getattr(before_file, "filename", "<unknown>"),
        after_filename=getattr(after_file, "filename", "<unknown>"),
    ):
        before_bytes = await before_file.read()
        after_bytes = await after_file.read()

        try:
            with _trace_span(
                req_id,
                trc_id,
                "service.make_ab_judge_result",
                trace=trace,
                parent_span="audio_ab_judge_endpoint",
                kind="service_call",
                io_in={
                    "before_bytes_len": len(before_bytes),
                    "after_bytes_len": len(after_bytes),
                    "mime_type": mime_type,
                    "prompt_len": len(str(prompt or "")),
                    "prompt_preview": str(prompt or "")[:200],
                    "llm_api_key_present": bool(str(llm_api_key or "").strip()),
                },
            ):
                out = tune_service.make_ab_judge_result(
                    prompt=prompt,
                    before_bytes=before_bytes,
                    after_bytes=after_bytes,
                    mime_type=mime_type,
                    llm_api_key=llm_api_key,
                    request_id=req_id,
                    trace_id=trc_id,
                    notify_fn=_noop_notify,
                    err_builder=build_error,
                )

            trace.emit(
                span="audio_ab_judge_endpoint",
                parent_span="",
                stage="summary",
                status="ok",
                kind="summary",
                io={
                    "out": {
                        "ok": bool((out or {}).get("ok")),
                        "winner": (out or {}).get("winner"),
                        "confidence": (out or {}).get("confidence"),
                        "elapsed_ms": (out or {}).get("elapsed_ms"),
                        "scores": api_events.summarize_for_trace((out or {}).get("scores") or {}),
                        "reason_preview": str((out or {}).get("reason") or "")[:240],
                    }
                },
            )
            return out
        except Exception as e:
            _log_exception("audio_ab_judge_endpoint_failed", request_id=req_id, trace_id=trc_id)

            trace.emit(
                span="audio_ab_judge_endpoint",
                parent_span="",
                stage="summary",
                status="error",
                kind="summary",
                fields={"error": str(e)},
                io={"out": {"ok": False, "error": str(e)}},
            )

            return build_error(code="ab_judge_failed", message=str(e), request_id=req_id, trace_id=trc_id)
        finally:
            api_events.clear_trace_context()
