# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/compat/service.py
"""兼容包装层。

主路径已由 `audio_agent.backend.routes.audio_tune` 直接调用
`audio_agent.agent.tuning.service`。
本模块保留给历史调用方和需要 `api.tuning_service` 事件源的兼容场景。
"""

import time
from typing import Any, cast

from audio_agent.agent.tuning import service as agent_tuning_service
from audio_agent.api.services.tuning.responses.builder import (
    postprocess_tune_service_output,
)
from audio_agent.api import events as api_events


def _emit_trace(
    request_id: str,
    trace_id: str,
    span: str,
    stage: str,
    status: str,
    **fields: Any,
) -> None:
    """执行 `_emit_trace` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        request_id (Any): 参数说明。
        trace_id (Any): 参数说明。
        span (Any): 参数说明。
        stage (Any): 参数说明。
        status (Any): 参数说明。
        **fields (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    payload_fields: dict[str, Any] = dict(fields)
    io_payload: Any = payload_fields.pop("io", {})
    if not isinstance(io_payload, dict):
        io_payload = {}
    io_payload = cast(dict[str, Any], io_payload)

    api_events.notify(
        api_events.build_trace_event(
            request_id=request_id,
            trace_id=trace_id,
            source="api.tuning_service",
            span=span,
            stage=stage,
            status=status,
            fields=payload_fields,
            io=io_payload,
        )
    )


def _trace_start(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    io_in: dict[str, Any],
    **fields: Any,
) -> float:
    """执行 `_trace_start` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        **fields (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    started = time.perf_counter()
    _emit_trace(
        request_id,
        trace_id,
        span,
        "start",
        "ok",
        io={"in": io_in},
        **fields,
    )
    return started


def _trace_end_ok(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    started: float,
    io_out: dict[str, Any],
    **fields: Any,
) -> None:
    """执行 `_trace_end_ok` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        **fields (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    _emit_trace(
        request_id,
        trace_id,
        span,
        "end",
        "ok",
        elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
        io={"out": io_out},
        **fields,
    )


def _trace_end_error(
    *,
    request_id: str,
    trace_id: str,
    span: str,
    started: float,
    error: Exception,
) -> None:
    """执行 `_trace_end_error` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    _emit_trace(
        request_id,
        trace_id,
        span,
        "end",
        "error",
        error=str(error),
        elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
    )


def _build_tune_service_io(
    *,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    upload_file: Any,
) -> dict[str, Any]:
    """执行 `_build_tune_service_io` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "mode": mode,
        "max_steps": max_steps,
        "min_step_ms": min_step_ms,
        "prompt_len": len(str(prompt or "")),
        "use_llm": use_llm,
        "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        "filename": getattr(upload_file, "filename", "<unknown>"),
    }


def run_audio_tune(
    upload_file: Any,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    logger: Any,
) -> dict[str, Any]:
    """运行audio tune。自动生成注释，请校验并补充。
    
    Args:
        upload_file (Any): 参数说明。
        mode (Any): 参数说明。
        max_steps (Any): 参数说明。
        min_step_ms (Any): 参数说明。
        prompt (Any): 参数说明。
        use_llm (Any): 参数说明。
        llm_api_key (Any): 参数说明。
        request_id (Any): 参数说明。
        trace_id (Any): 参数说明。
        logger (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    span = "tuning_service.run_audio_tune"

    started = _trace_start(
        request_id=request_id,
        trace_id=trace_id,
        span=span,
        mode=mode,
        io_in=_build_tune_service_io(
            mode=mode,
            max_steps=max_steps,
            min_step_ms=min_step_ms,
            prompt=prompt,
            use_llm=use_llm,
            llm_api_key=llm_api_key,
            upload_file=upload_file,
        ),
    )
    try:
        out = agent_tuning_service.run_audio_tune(
            upload_file=upload_file,
            mode=mode,
            max_steps=max_steps,
            min_step_ms=min_step_ms,
            prompt=prompt,
            use_llm=use_llm,
            llm_api_key=llm_api_key,
            request_id=request_id,
            trace_id=trace_id,
            logger=logger,
        )

        out = postprocess_tune_service_output(
            out=out,
            request_id=request_id,
            trace_id=trace_id,
            requested_mode=str(mode or "agent"),
            resolved_mode="agent",
            max_steps=max_steps,
        )

        _trace_end_ok(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            io_out={
                "ok": bool((out or {}).get("ok")),
                "mode_requested": (out or {}).get("mode_requested"),
                "mode_resolved": (out or {}).get("mode_resolved"),
                "history_len": len((out or {}).get("history") or []),
                "actions_len": len((out or {}).get("actions") or []),
            },
        )
        return out
    except Exception as e:
        _trace_end_error(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            error=e,
        )
        raise


def make_ab_judge_result(
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    before_mime_type: str | None,
    after_mime_type: str | None,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn: Any,
    err_builder: Any,
) -> dict[str, Any]:
    """执行 `make_ab_judge_result` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        prompt (Any): 参数说明。
        before_bytes (Any): 参数说明。
        after_bytes (Any): 参数说明。
        mime_type (Any): 参数说明。
        before_mime_type (Any): 参数说明。
        after_mime_type (Any): 参数说明。
        llm_api_key (Any): 参数说明。
        request_id (Any): 参数说明。
        trace_id (Any): 参数说明。
        notify_fn (Any): 参数说明。
        err_builder (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    span = "tuning_service.make_ab_judge_result"

    started = _trace_start(
        request_id=request_id,
        trace_id=trace_id,
        span=span,
        mime_type=mime_type,
        io_in={
            "prompt_len": len(str(prompt or "")),
            "before_bytes_len": len(before_bytes),
            "after_bytes_len": len(after_bytes),
            "mime_type": mime_type,
            "before_mime_type": before_mime_type,
            "after_mime_type": after_mime_type,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
    )
    try:
        out = agent_tuning_service.make_ab_judge_result(
            prompt=prompt,
            before_bytes=before_bytes,
            after_bytes=after_bytes,
            mime_type=mime_type,
            before_mime_type=before_mime_type,
            after_mime_type=after_mime_type,
            llm_api_key=llm_api_key,
            request_id=request_id,
            trace_id=trace_id,
            notify_fn=notify_fn,
            err_builder=err_builder,
        )

        _trace_end_ok(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            io_out={
                "ok": bool((out or {}).get("ok")),
                "winner": (out or {}).get("winner"),
                "confidence": (out or {}).get("confidence"),
                "elapsed_ms": (out or {}).get("elapsed_ms"),
            },
        )
        return out
    except Exception as e:
        _trace_end_error(
            request_id=request_id,
            trace_id=trace_id,
            span=span,
            started=started,
            error=e,
        )
        raise
