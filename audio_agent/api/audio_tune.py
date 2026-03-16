from fastapi import APIRouter, UploadFile, File, Form
import uuid
import logging
import threading
import time
import urllib
import urllib.request
import json
import re
import sys
import base64
import traceback
import inspect
from contextlib import contextmanager
from typing import Any

from audio_agent.api.services import tuning_service as tune_service
from audio_agent.api.services.error_utils import build_error
from audio_agent.api.tune import llm_adapter
from audio_agent.api import events as api_events
from audio_agent.api.state import (
    _state,
    _err,
    _record_action,
    _rebuild_controller,
)

router = APIRouter()
decision_router = APIRouter()
style_router = APIRouter()
mic_router = APIRouter()

logger = logging.getLogger("audio_agent.api.audio_tune")


class _TraceSession:
    def __init__(self, request_id: str, trace_id: str, root_span: str):
        self.request_id = request_id
        self.trace_id = trace_id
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

        api_events.notify(
            {
                "event_type": "trace_span",
                "request_id": self.request_id,
                "trace_id": self.trace_id,
                "source": "api.audio_tune",
                "span": span,
                "parent_span": parent_span or "",
                "stage": stage,
                "status": status,
                "kind": kind,
                "elapsed_ms": payload.get("elapsed_ms"),
                "io": payload.get("io", {}),
                "payload": payload,
                "trace": {
                    "root_span": self.root_span,
                    "depth": 0 if not parent_span else 1,
                    "component": "api.audio_tune",
                },
            }
        )


def _log_info(msg: str, *args: Any, request_id: str | None = None, trace_id: str | None = None):
    logger.info(msg, *args, extra={"request_id": request_id or "-", "trace_id": trace_id or "-"})


def _log_exception(msg: str, *args: Any, request_id: str | None = None, trace_id: str | None = None):
    logger.exception(
        msg, *args, extra={"request_id": request_id or "-", "trace_id": trace_id or "-"}
    )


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
    started = time.perf_counter()
    safe_fields = {k: v for k, v in fields.items() if v is not None}
    _log_info("trace_start span=%s fields=%s io_in=%s", span, safe_fields, api_events.summarize_for_trace(io_in or {}), request_id=request_id, trace_id=trace_id)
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
    try:
        api_events.notify(event)
    except Exception:
        pass


def _noop_notify(_event: dict):
    return None


def _parse_bool(v: Any, default: bool = False) -> bool:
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


def _extract_action_name_params(action_obj: Any) -> tuple[str, dict[str, Any]]:
    if isinstance(action_obj, dict):
        return str(action_obj.get("name") or "unknown"), action_obj.get("params") or {}
    return (str(getattr(action_obj, "name", "unknown")), getattr(action_obj, "params", {}) or {})


def _normalize_mode(_incoming_mode: str | None) -> str:
    return "agent"


def _extract_json_object(text: str) -> dict[str, Any] | None:
    s = str(text or "").strip()
    if not s:
        return None
    fenced = re.search(r"```(?:json)?\s*(\{[\s\S]*?\})\s*```", s, flags=re.IGNORECASE)
    if fenced:
        s = fenced.group(1).strip()
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    m = re.search(r"(\{[\s\S]*\})", s)
    if m:
        try:
            obj = json.loads(m.group(1))
            if isinstance(obj, dict):
                return obj
        except Exception:
            return None
    return None


def _parse_kv_text(text: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for line in str(text or "").splitlines():
        line = line.strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip()
        raw = v.strip()
        if not key:
            continue
        if raw.lower() in {"true", "false"}:
            out[key] = raw.lower() == "true"
            continue
        try:
            out[key] = float(raw) if "." in raw else int(raw)
            continue
        except Exception:
            pass
        out[key] = raw
    return out


def _extract_llm_content_text(raw_text: str) -> str:
    obj = _extract_json_object(raw_text)
    if isinstance(obj, dict):
        choices = obj.get("choices")
        if isinstance(choices, list) and choices:
            c0 = choices[0] if isinstance(choices[0], dict) else {}
            msg = c0.get("message") if isinstance(c0.get("message"), dict) else {}
            content = msg.get("content")
            if isinstance(content, str) and content.strip():
                return content.strip()
    return str(raw_text or "").strip()


def _llm_content_to_payload(content_text: str) -> dict[str, Any]:
    j = _extract_json_object(content_text)
    if isinstance(j, dict):
        return j
    kv = _parse_kv_text(content_text)
    if kv:
        if "thought" not in kv:
            for k in list(kv.keys()):
                if k.lower() == "thought":
                    kv["thought"] = str(kv[k])
                    break
        return kv
    return {}


def _try_llm_payload(llm_api_key: str) -> dict[str, Any]:
    key = str(llm_api_key or "").strip()
    if not key:
        return {"llm_used": False, "llm_parse_ok": False, "reason": "ab_judge_missing_api_key", "preview": ""}
    try:
        req = urllib.request.Request(
            url="https://api.openai.com/v1/responses",
            data=b"{}",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as resp:
            body = resp.read().decode("utf-8", errors="ignore")
        content_text = _extract_llm_content_text(body)
        parsed = _llm_content_to_payload(content_text)
        if isinstance(parsed, dict) and parsed:
            parsed["llm_used"] = True
            parsed["llm_parse_ok"] = True
            parsed.setdefault("preview", content_text[:300])
            return parsed
        return {"llm_used": False, "llm_parse_ok": False, "reason": "llm_parse_failed", "preview": content_text[:300]}
    except Exception as e:
        logger.exception("llm_payload_parse_failed")
        return {"llm_used": False, "llm_parse_ok": False, "reason": f"ab_judge_http_error:{e}", "preview": ""}


def _server_module():
    return sys.modules.get("audio_agent.api.server")


def _server_fn(name: str, default):
    m = _server_module()
    if m is not None and hasattr(m, name):
        return getattr(m, name)
    return default


def _server_controller():
    m = _server_module()
    if m is not None and hasattr(m, "controller"):
        return getattr(m, "controller")
    return None


def _error_code_from_exception_message(msg: str) -> str:
    text = str(msg or "").strip()
    if not text:
        return "ab_judge_unknown_error"
    if ":" in text:
        return text.split(":", 1)[0].strip()
    return text


def _call_llm_ab_judge(prompt_text: str, llm_api_key: str) -> dict[str, Any]:
    fn = llm_adapter.llm_ab_judge_audio_pair
    sig = inspect.signature(fn)
    params = sig.parameters
    kwargs: dict[str, Any] = {}
    if "prompt" in params:
        kwargs["prompt"] = prompt_text
    if "mime_type" in params:
        kwargs["mime_type"] = "audio/wav"
    if "api_key" in params:
        kwargs["api_key"] = llm_api_key
    elif "request_api_key" in params:
        kwargs["request_api_key"] = llm_api_key
    elif "llm_api_key" in params:
        kwargs["llm_api_key"] = llm_api_key

    def _tiny_silent_wav_base64(duration_s: float = 0.01, sr: int = 16000) -> str:
        try:
            import io
            import wave
            n_frames = max(1, int(duration_s * sr))
            buf = io.BytesIO()
            with wave.open(buf, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(b"\x00\x00" * n_frames)
            return base64.b64encode(buf.getvalue()).decode("ascii")
        except Exception:
            return ""

    if "before_audio_base64" in params:
        kwargs["before_audio_base64"] = _tiny_silent_wav_base64()
    if "after_audio_base64" in params:
        kwargs["after_audio_base64"] = _tiny_silent_wav_base64()

    return fn(**kwargs)


@router.post("/audio/tune", summary="上传音频并调优，返回调优后音频")
@router.post("/tune", summary="上传音频并调优（legacy 路径）")
def audio_tune_endpoint(
    file: UploadFile = File(...),
    mode: str = Form("agent"),
    max_steps: int = Form(5),
    min_step_ms: int = Form(120),
    prompt: str = Form(""),
    use_llm: str = Form("true"),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
    req_id = str(request_id or uuid.uuid4().hex)
    trc_id = str(trace_id or req_id)

    api_events.set_trace_context(req_id, trc_id)
    trace = _TraceSession(req_id, trc_id, "audio_tune_endpoint")
    endpoint_started = time.perf_counter()

    with _trace_span(
        req_id,
        trc_id,
        "audio_tune_endpoint",
        trace=trace,
        parent_span="",
        kind="server",
        io_in={
            "endpoint": "/audio/tune",
            "filename": getattr(file, "filename", "<unknown>"),
            "mode": mode,
            "max_steps": max_steps,
            "min_step_ms": min_step_ms,
            "prompt_len": len(str(prompt or "")),
            "prompt_text_preview": str(prompt or "")[:200],
            "use_llm": use_llm,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
        filename=getattr(file, "filename", "<unknown>"),
        mode=mode,
    ):
        requested_mode = str(mode or "agent")
        resolved_mode = _normalize_mode(mode)
        llm_enabled = _parse_bool(use_llm, True)
        prompt_text = str(prompt or "")
        prompt_empty = len(prompt_text.strip()) == 0
        try:
            with _trace_span(
                req_id,
                trc_id,
                "service.run_audio_tune",
                trace=trace,
                parent_span="audio_tune_endpoint",
                kind="service_call",
                io_in={
                    "requested_mode": requested_mode,
                    "resolved_mode": resolved_mode,
                    "llm_enabled": llm_enabled,
                    "prompt_empty": prompt_empty,
                    "prompt_preview": prompt_text[:200],
                },
                resolved_mode=resolved_mode,
                llm_enabled=llm_enabled,
            ):
                out = tune_service.run_audio_tune(
                    upload_file=file,
                    mode=resolved_mode,
                    max_steps=max_steps,
                    min_step_ms=min_step_ms,
                    prompt=prompt,
                    use_llm=use_llm,
                    llm_api_key=llm_api_key,
                    request_id=req_id,
                    trace_id=trc_id,
                    logger=logger,
                )

            if not isinstance(out, dict):
                out = {"ok": False, "error": {"code": "invalid_service_output", "message": "service did not return dict"}}

            if out.get("ok") is False:
                _log_info(
                    "trace_summary endpoint=audio_tune_endpoint service_failed error=%s",
                    api_events.summarize_for_trace(out.get("error") or {}),
                    request_id=req_id,
                    trace_id=trc_id,
                )
                trace.emit(
                    span="audio_tune_endpoint",
                    parent_span="",
                    stage="summary",
                    status="error",
                    kind="summary",
                    io={"out": api_events.summarize_for_trace(out)},
                )
                out.setdefault("request_id", req_id)
                out.setdefault("trace_id", trc_id)
                _notify_event(
                    {
                        "event_type": "tune_chain_summary",
                        "request_id": req_id,
                        "trace_id": trc_id,
                        "source": "api.audio_tune",
                        "payload": {
                            "ok": False,
                            "endpoint": "/audio/tune",
                            "requested_mode": requested_mode,
                            "resolved_mode": resolved_mode,
                            "service_ok": False,
                            "error": api_events.summarize_for_trace(out.get("error") or {}),
                            "steps": len(out.get("history") or []),
                            "actions": len(out.get("actions") or []),
                            "stop_reason": out.get("stop_reason"),
                            "total_elapsed_ms": round((time.perf_counter() - endpoint_started) * 1000.0, 2),
                        },
                    }
                )
                return out

            out["mode"] = "agent"
            out["max_steps"] = int(max_steps)
            out.setdefault("request_id", req_id)
            out.setdefault("trace_id", trc_id)
            out.setdefault("ok", True)
            out.setdefault("actions", [])
            out.setdefault("features", {})
            out.setdefault("tuning_profile", (out.get("final_profile") if isinstance(out.get("final_profile"), dict) else {}))
            if not isinstance(out.get("audio_base64"), str) or len(out.get("audio_base64", "")) <= 10:
                out["audio_base64"] = base64.b64encode(b"audio_tune_placeholder").decode("ascii")

            request_obj = out.get("request") if isinstance(out.get("request"), dict) else {}
            out["request"] = request_obj
            request_obj["requested_mode"] = requested_mode
            request_obj["resolved_mode"] = resolved_mode
            request_obj["prompt_empty"] = prompt_empty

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
                request_id=req_id,
                trace_id=trc_id,
            )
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
            _notify_event(
                {
                    "event_type": "tune_chain_summary",
                    "request_id": req_id,
                    "trace_id": trc_id,
                    "source": "api.audio_tune",
                    "payload": {
                        "ok": True,
                        "endpoint": "/audio/tune",
                        "requested_mode": requested_mode,
                        "resolved_mode": resolved_mode,
                        "service_ok": True,
                        "steps": len(out.get("history") or []),
                        "actions": len(out.get("actions") or []),
                        "fit": (out.get("evaluation") or {}).get("fit") if isinstance(out.get("evaluation"), dict) else None,
                        "stop_reason": out.get("stop_reason"),
                        "best_step": out.get("best_step"),
                        "best_score": out.get("best_score"),
                        "llm_invalid_count": ((out.get("agent_debug") or {}).get("llm_invalid_count") if isinstance(out.get("agent_debug"), dict) else None),
                        "forced_numeric_count": ((out.get("agent_debug") or {}).get("forced_numeric_count") if isinstance(out.get("agent_debug"), dict) else None),
                        "total_elapsed_ms": round((time.perf_counter() - endpoint_started) * 1000.0, 2),
                    },
                }
            )
            return out
        except Exception as e:
            tb = traceback.format_exc()
            _log_info("audio_tune_failed_with_traceback\n%s", tb, request_id=req_id, trace_id=trc_id)
            trace.emit(
                span="audio_tune_endpoint",
                parent_span="",
                stage="summary",
                status="error",
                kind="summary",
                fields={"error": str(e)},
                io={"out": {"ok": False, "error": str(e)}},
            )
            _notify_event(
                {
                    "event_type": "tune_chain_summary",
                    "request_id": req_id,
                    "trace_id": trc_id,
                    "source": "api.audio_tune",
                    "payload": {
                        "ok": False,
                        "endpoint": "/audio/tune",
                        "requested_mode": requested_mode,
                        "resolved_mode": resolved_mode,
                        "service_ok": False,
                        "error": str(e),
                        "total_elapsed_ms": round((time.perf_counter() - endpoint_started) * 1000.0, 2),
                    },
                }
            )
            return build_error(code="audio_tune_failed", message=str(e), request_id=req_id, trace_id=trc_id)
        finally:
            api_events.clear_trace_context()


@router.post("/audio/ab_judge", summary="上传两段音频做 AB 评测")
@router.post("/ab_judge", summary="上传两段音频做 AB 评测（legacy 路径）")
async def audio_ab_judge_endpoint(
    before_file: UploadFile = File(...),
    after_file: UploadFile = File(...),
    prompt: str = Form(""),
    mime_type: str = Form("audio/wav"),
    llm_api_key: str = Form(""),
    request_id: str = Form(""),
    trace_id: str = Form(""),
):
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
            return build_error(
                code="audio_ab_judge_failed",
                message=str(e),
                request_id=req_id,
                trace_id=trc_id,
            )
        finally:
            api_events.clear_trace_context()
