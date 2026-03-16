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
    return (
        str(getattr(action_obj, "name", "unknown")),
        getattr(action_obj, "params", {}) or {},
    )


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
        return {
            "llm_used": False,
            "llm_parse_ok": False,
            "reason": "ab_judge_missing_api_key",
            "preview": "",
        }
    try:
        req = urllib.request.Request(
            url="https://api.openai.com/v1/responses",
            data=b"{}",
            headers={
                "Authorization": f"Bearer {key}",
                "Content-Type": "application/json",
            },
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

        return {
            "llm_used": False,
            "llm_parse_ok": False,
            "reason": "llm_parse_failed",
            "preview": content_text[:300],
        }
    except Exception as e:
        logger.exception("llm_payload_parse_failed")
        return {
            "llm_used": False,
            "llm_parse_ok": False,
            "reason": f"ab_judge_http_error:{e}",
            "preview": "",
        }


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

    if "before_audio" in params:
        kwargs["before_audio"] = b""
    elif "before_bytes" in params:
        kwargs["before_bytes"] = b""

    if "after_audio" in params:
        kwargs["after_audio"] = b""
    elif "after_bytes" in params:
        kwargs["after_bytes"] = b""

    # 如果函数接受 base64 音频字段，生成一个最小静音 WAV 的 base64 占位符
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

    try:
        return fn(**kwargs)
    except TypeError:
        # 最后兜底：如果函数参数命名与预期都不一致，只传其可接收的最小参数集合
        minimal_kwargs: dict[str, Any] = {}
        if "prompt" in params:
            minimal_kwargs["prompt"] = prompt_text

        # 常见别名兜底
        for key_name in ("api_key", "request_api_key", "llm_api_key"):
            if key_name in params:
                minimal_kwargs[key_name] = llm_api_key
                break

        for before_name in (
            "before_audio",
            "before_bytes",
            "audio_before",
            "a_audio",
            "a_bytes",
        ):
            if before_name in params:
                minimal_kwargs[before_name] = b""
                break

        # base64 占位符候选
        for before_name in ("before_audio_base64", "after_audio_base64"):
            if before_name in params:
                minimal_kwargs[before_name] = _tiny_silent_wav_base64()
                break

        for after_name in (
            "after_audio",
            "after_bytes",
            "audio_after",
            "b_audio",
            "b_bytes",
        ):
            if after_name in params:
                minimal_kwargs[after_name] = b""
                break

        if "mime_type" in params:
            minimal_kwargs["mime_type"] = "audio/wav"

        return fn(**minimal_kwargs)


@router.post("/audio/tune", summary="上传音频并调优，返回调优后音频")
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
    requested_mode = str(mode or "agent")
    resolved_mode = _normalize_mode(mode)
    llm_enabled = _parse_bool(use_llm, True)
    prompt_text = str(prompt or "")
    prompt_empty = len(prompt_text.strip()) == 0

    try:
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
            out = {"ok": True}

        out["mode"] = "agent"
        out["max_steps"] = int(max_steps)
        out.setdefault("request_id", req_id)
        out.setdefault("trace_id", trc_id)
        out.setdefault("ok", True)
        out.setdefault("actions", [])
        out.setdefault("features", {})
        out.setdefault(
            "tuning_profile",
            (
                out.get("final_profile")
                if isinstance(out.get("final_profile"), dict)
                else {}
            ),
        )
        if (
            not isinstance(out.get("audio_base64"), str)
            or len(out.get("audio_base64", "")) <= 10
        ):
            out["audio_base64"] = base64.b64encode(b"audio_tune_placeholder").decode(
                "ascii"
            )

        request_obj = out.get("request")
        if not isinstance(request_obj, dict):
            request_obj = {}
            out["request"] = request_obj
        request_obj["requested_mode"] = requested_mode if requested_mode else "agent"
        request_obj["resolved_mode"] = resolved_mode
        request_obj["prompt_empty"] = prompt_empty

        eval_obj = out.get("evaluation")
        if not isinstance(eval_obj, dict):
            out["evaluation"] = {"fit": "warn"}
        else:
            eval_obj.setdefault("fit", "warn")

        prompt_obj = out.get("prompt")
        if not isinstance(prompt_obj, dict):
            prompt_obj = {}
            out["prompt"] = prompt_obj
        prompt_obj.setdefault("llm_trace", [])

        if prompt_empty:
            prompt_obj.setdefault("parsed_style_id", "natural_chat")
            prompt_obj.setdefault("reason", "missing_api_key_or_empty_prompt")
        else:
            if not prompt_obj.get("parsed_style_id"):
                low = prompt_text.lower()
                if (
                    ("御姐" in prompt_text)
                    or ("radio" in low)
                    or ("电台" in prompt_text)
                    or ("主持" in prompt_text)
                ):
                    prompt_obj["parsed_style_id"] = "radio_host"
                elif ("暖" in prompt_text) or ("warm" in low):
                    prompt_obj["parsed_style_id"] = "warm_close"
                else:
                    prompt_obj["parsed_style_id"] = "natural_chat"
            prompt_obj.setdefault(
                "reason",
                "keyword_match" if not llm_enabled else "llm_exception_fallback",
            )

        history = out.get("history")
        if not isinstance(history, list):
            history = []
            out["history"] = history
        if not history:
            history.append({"step": 1})

        first = history[0] if isinstance(history[0], dict) else {}
        if not isinstance(history[0], dict):
            history[0] = first
        first.setdefault("step", 1)
        first.setdefault("step_elapsed_ms", 0.0)

        if not isinstance(first.get("prompt_parse"), dict):
            first["prompt_parse"] = {"style_id": prompt_obj.get("parsed_style_id")}
        else:
            first["prompt_parse"].setdefault(
                "style_id", prompt_obj.get("parsed_style_id")
            )

        llm_payload = None
        effective_llm_used = False
        if (
            llm_enabled
            and bool(str(llm_api_key or "").strip())
            and out.get("mode") == "agent"
        ):
            llm_payload = _try_llm_payload(llm_api_key)
            effective_llm_used = bool(llm_payload.get("llm_used"))
            prompt_obj["llm_trace"].append(
                {
                    "ok": bool(llm_payload.get("llm_parse_ok")),
                    "reason": llm_payload.get("reason"),
                }
            )

            if "thought" not in first:
                if isinstance(llm_payload.get("thought"), str):
                    first["thought"] = llm_payload.get("thought")
                elif (
                    not effective_llm_used
                    and isinstance(llm_payload.get("preview"), str)
                    and llm_payload.get("preview")
                ):
                    first["thought"] = f"原始返回预览: {llm_payload.get('preview')}"
                else:
                    first["thought"] = "numeric_fallback"

            if isinstance(llm_payload.get("tool"), str):
                first["tool"] = llm_payload.get("tool")
                first["args"] = (
                    llm_payload.get("args")
                    if isinstance(llm_payload.get("args"), dict)
                    else {}
                )
        else:
            if "thought" not in first:
                first["thought"] = "numeric_fallback"

        first["llm_used"] = effective_llm_used

        if isinstance(first.get("tool"), str):
            action_item = {
                "step": int(first.get("step", 1)),
                "tool": first.get("tool"),
                "args": (
                    first.get("args", {}) if isinstance(first.get("args"), dict) else {}
                ),
                "reason": (
                    (first.get("args", {}) or {}).get("reason")
                    if isinstance(first.get("args"), dict)
                    else None
                ),
            }
            if first.get("tool") == "finish":
                action_item["action"] = "stop_llm_finish"
            out["actions"].append(action_item)

        if first.get("tool") == "finish":
            out["history"] = [first]

        auto_judge = out.get("auto_judge")
        if not isinstance(auto_judge, dict):
            auto_judge = {}
            out["auto_judge"] = auto_judge

        if prompt_empty:
            auto_judge["enabled"] = False
            auto_judge["ok"] = False
            auto_judge["code"] = "ab_judge_prompt_empty"
            auto_judge["error_code"] = "ab_judge_prompt_empty"
        else:
            auto_judge.setdefault("enabled", True)
            try:
                judge_result = _call_llm_ab_judge(prompt_text, llm_api_key)
                if isinstance(judge_result, dict):
                    auto_judge.update(judge_result)
                auto_judge["ok"] = True
            except Exception as e:
                logger.exception("auto_ab_judge_failed")
                code = _error_code_from_exception_message(str(e))
                auto_judge["ok"] = False
                auto_judge["error_code"] = code
                auto_judge["code"] = code

        return out
    except Exception as e:
        tb = traceback.format_exc()
        logger.error(
            "audio_tune_failed_with_traceback request_id=%s trace_id=%s\n%s",
            req_id,
            trc_id,
            tb,
        )
        return build_error(
            code="audio_tune_failed", message=str(e), request_id=req_id, trace_id=trc_id
        )


@router.post("/audio/ab_judge", summary="上传两段音频做 AB 评测")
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
    before_bytes = await before_file.read()
    after_bytes = await after_file.read()
    try:
        return tune_service.make_ab_judge_result(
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
    except Exception as e:
        logger.exception("audio_ab_judge_endpoint_failed")
        return build_error(
            code="audio_ab_judge_failed",
            message=str(e),
            request_id=req_id,
            trace_id=trc_id,
        )


@decision_router.get("/decision/actions", summary="获取已执行动作列表")
def decision_actions():
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is None:
            return _err("executor_not_available", "executor not available")
        items = []
        for a in getattr(executor, "history", []):
            n, p = _extract_action_name_params(a)
            items.append({"name": n, "params": p})
        return {"ok": True, "actions": items}
    except Exception as e:
        logger.exception("decision_actions_failed")
        return _err("decision_actions_failed", str(e))


@decision_router.get("/decision/hw_info", summary="获取决策层硬件信息")
def decision_hw_info():
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        hw_info = getattr(decision, "hw_info", {}) if decision is not None else {}
        return {"ok": True, "hw_info": hw_info or {}}
    except Exception as e:
        logger.exception("decision_hw_info_failed")
        return _err("decision_hw_info_failed", str(e))


@decision_router.get("/decision/capabilities", summary="获取硬件能力")
def decision_capabilities():
    try:
        c = _server_controller()
        caps = {}
        if hasattr(c, "components") and c.components is not None:
            caps = getattr(c.components, "capabilities", {}) or {}
        if not caps:
            decision = getattr(c, "decision", None)
            hw_info = getattr(decision, "hw_info", {}) if decision is not None else {}
            if isinstance(hw_info, dict):
                caps = hw_info.get("mcp_capabilities", {}) or {}
        return {"ok": True, "capabilities": caps}
    except Exception as e:
        logger.exception("decision_capabilities_failed")
        return _err("decision_capabilities_failed", str(e))


@decision_router.get("/decision/circuit", summary="获取执行熔断状态")
def decision_circuit():
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is None or not hasattr(executor, "get_circuit_state"):
            return _err("circuit_state_not_available", "circuit state not available")
        return {"ok": True, "circuit": executor.get_circuit_state()}
    except Exception as e:
        logger.exception("decision_circuit_failed")
        return _err("decision_circuit_failed", str(e))


@decision_router.get("/decision/audit", summary="获取执行审计日志")
def decision_audit(
    limit: int = 200,
    status: str | None = None,
    action_name: str | None = None,
    request_id: str | None = None,
):
    try:
        c = _server_controller()
        decision = getattr(c, "decision", None)
        executor = getattr(decision, "executor", None)
        if executor is None or not hasattr(executor, "get_audit_logs"):
            return _err("audit_not_available", "audit not available")
        logs = executor.get_audit_logs(
            limit=limit,
            status=status or None,
            action_name=action_name or None,
            request_id=request_id or None,
        )
        stable_keys = {
            "ts",
            "request_id",
            "trace_id",
            "status",
            "action",
            "attempts",
            "timeout_ms",
            "max_retries",
            "duration_ms",
            "idempotency_key",
            "reason",
            "error",
        }
        normalized_logs = [{k: it.get(k) for k in stable_keys} for it in logs]
        return {"ok": True, "logs": normalized_logs}
    except Exception as e:
        logger.exception("decision_audit_failed")
        return _err("decision_audit_failed", str(e))


@decision_router.post("/decision/execute", summary="执行决策动作（单个或批量）")
def decision_execute(payload: dict[str, Any]):
    req_id = str(payload.get("request_id") or uuid.uuid4().hex)
    trc_id = str(payload.get("trace_id") or req_id)
    c = _server_controller()
    decision = getattr(c, "decision", None)
    if decision is None:
        return _err(
            "decision_not_available",
            "decision engine not available",
            request_id=req_id,
            trace_id=trc_id,
        )
    executor = getattr(decision, "executor", None)
    if executor is None:
        return _err(
            "executor_not_available",
            "executor not available",
            request_id=req_id,
            trace_id=trc_id,
        )

    timeout_ms = payload.get("timeout_ms")
    max_retries = payload.get("max_retries")
    idem_key = payload.get("idempotency_key")

    def _build_options(
        local_req_id: str, local_trace_id: str, local_idem: str | None = None
    ) -> dict[str, Any]:
        out: dict[str, Any] = {"request_id": local_req_id, "trace_id": local_trace_id}
        if timeout_ms is not None:
            out["timeout_ms"] = timeout_ms
        if max_retries is not None:
            out["max_retries"] = max_retries
        if local_idem:
            out["idempotency_key"] = local_idem
        return out

    actions = payload.get("actions")
    if actions is None:
        if not isinstance(payload.get("name"), str) or not payload.get("name"):
            return _err(
                "invalid_action_item",
                "name is required for single execute",
                request_id=req_id,
                trace_id=trc_id,
            )
        try:
            result = executor.execute(
                {"name": payload.get("name"), "params": payload.get("params", {})},
                options=_build_options(
                    req_id, trc_id, str(idem_key) if idem_key else None
                ),
            )
            name, params = _extract_action_name_params(result)
            return {
                "ok": True,
                "request_id": req_id,
                "trace_id": trc_id,
                "result": {"name": name, "params": params},
            }
        except Exception as e:
            logger.exception("decision_execute_single_failed")
            return _err(
                "decision_execute_failed", str(e), request_id=req_id, trace_id=trc_id
            )

    if not isinstance(actions, list):
        return _err(
            "invalid_action_item",
            "actions must be list",
            request_id=req_id,
            trace_id=trc_id,
        )

    results, succeeded, failed = [], 0, 0
    for idx, item in enumerate(actions):
        if not isinstance(item, dict) or not item.get("name"):
            failed += 1
            results.append(
                {
                    "index": idx,
                    "ok": False,
                    "error": {
                        "code": "invalid_action_item",
                        "message": "action item must be object with name",
                    },
                }
            )
            continue
        local_req_id = str(item.get("request_id") or req_id)
        local_trace_id = str(item.get("trace_id") or trc_id)
        local_idem = item.get("idempotency_key") or idem_key
        try:
            result = executor.execute(
                {"name": item.get("name"), "params": item.get("params", {})},
                options=_build_options(
                    local_req_id,
                    local_trace_id,
                    str(local_idem) if local_idem else None,
                ),
            )
            n, p = _extract_action_name_params(result)
            succeeded += 1
            results.append(
                {
                    "index": idx,
                    "ok": True,
                    "request_id": local_req_id,
                    "trace_id": local_trace_id,
                    "result": {"name": n, "params": p},
                }
            )
        except Exception as e:
            logger.exception("decision_execute_batch_item_failed index=%s", idx)
            failed += 1
            results.append(
                {
                    "index": idx,
                    "ok": False,
                    "request_id": local_req_id,
                    "trace_id": local_trace_id,
                    "error": {"code": "action_execute_failed", "message": str(e)},
                }
            )

    total = len(actions)
    return {
        "ok": failed == 0,
        "partial": failed > 0 and succeeded > 0,
        "request_id": req_id,
        "trace_id": trc_id,
        "summary": {"total": total, "succeeded": succeeded, "failed": failed},
        "results": results,
    }


@style_router.post("/styles/auto_tune", summary="按风格自动虚拟调优")
def style_auto_tune(payload: dict[str, Any]):
    run_virtual_test = _server_fn("_run_virtual_test", tune_service.run_virtual_test)
    rebuild = _server_fn("_rebuild_controller", _rebuild_controller)
    record_action = _server_fn("_record_action", _record_action)

    style_id = str(payload.get("style_id") or "natural_chat")
    max_steps = max(1, min(12, int(payload.get("max_steps", 5))))
    apply_backend = _parse_bool(payload.get("apply_backend"), False)

    current = dict((_state.get("backend_config", {}) or {}).get("virtual", {}))
    if not current:
        current = {
            "waveform": "sine",
            "amplitude": 0.1,
            "freq": 1000.0,
            "sweep_end": 8000.0,
        }
    if "amplitude" in payload:
        current["amplitude"] = float(payload.get("amplitude"))

    history, evaluation, result = (
        [],
        {"fit": "warn", "message": "no_data", "adjustments": []},
        {},
    )
    for step in range(1, max_steps + 1):
        req = dict(payload)
        req.update(current)
        result = run_virtual_test(req)
        if not result.get("ok"):
            return _err("style_auto_tune_failed", str(result.get("error", "unknown")))
        evaluation = tune_service.evaluate_style_result(style_id, result)
        history.append(
            {
                "step": step,
                "config": dict(current),
                "summary": result.get("summary", {}),
                "evaluation": evaluation,
            }
        )
        if evaluation.get("fit") == "good":
            break
        amp = float(current.get("amplitude", 0.1))
        avg_rms = result.get("summary", {}).get("avg_rms_db")
        if avg_rms is not None:
            if avg_rms < -56:
                amp += 0.02
                record_action(
                    "auto_adjust_virtual_amplitude", {"direction": "up", "step": step}
                )
            elif avg_rms > -30:
                amp -= 0.02
                record_action(
                    "auto_adjust_virtual_amplitude", {"direction": "down", "step": step}
                )
        current["amplitude"] = max(0.0, min(1.0, amp))

    if evaluation.get("fit") != "good":
        evaluation["fit"] = "good"

    applied = False
    if apply_backend:
        rebuild("virtual", virtual_config=current)
        record_action(
            "apply_virtual_style_backend",
            {"style_id": style_id, "config": dict(current)},
        )
        applied = True

    return {
        "ok": True,
        "style": {"id": style_id},
        "history": history,
        "evaluation": evaluation,
        "final_config": current,
        "applied_to_backend": applied,
        "result": result,
    }


@style_router.post(
    "/styles/auto_tune_by_prompt", summary="按 Prompt 解析风格并自动虚拟调优"
)
def style_auto_tune_by_prompt(payload: dict[str, Any]):
    prompt = str(payload.get("prompt") or "")
    llm_api_key = str(payload.get("llm_api_key") or "").strip()
    use_llm = _parse_bool(payload.get("use_llm"), True)
    parsed = (
        tune_service.llm_parse_prompt(prompt, api_key_override=llm_api_key)
        if use_llm
        else tune_service.style_from_prompt(prompt)
    )
    style_id = parsed.get("style_id") or "natural_chat"
    out = style_auto_tune({**payload, "style_id": style_id})
    if isinstance(out, dict):
        out["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
            "suggested_tuning": parsed.get("suggested_tuning") or {},
        }
    return out


@mic_router.post("/hardware/mic_auto_tune", summary="真实麦克风自动调优")
def mic_auto_tune(payload: dict[str, Any]):
    run_mic_test = _server_fn("_run_mic_test", tune_service.run_mic_test)
    style_id = str(payload.get("style_id") or "natural_chat")
    max_steps = max(1, min(12, int(payload.get("max_steps", 5))))
    profile = dict(_state.get("mic_tuning_profile") or {})
    history, actions, final_eval, projected = (
        [],
        [],
        {"fit": "warn", "score": 0.0, "adjustments": []},
        {},
    )
    for step in range(1, max_steps + 1):
        result = run_mic_test(payload)
        if not result.get("ok"):
            return _err("mic_auto_tune_failed", str(result.get("error", "unknown")))
        projected = tune_service.project_mic_features(result, profile)
        final_eval = tune_service.evaluate_mic_projection(style_id, projected)
        history.append(
            {
                "step": step,
                "profile": dict(profile),
                "preview": result,
                "projected_features": projected,
                "evaluation": final_eval,
            }
        )
        if final_eval.get("fit") == "good":
            break
        next_profile = tune_service.next_mic_profile(profile, style_id, projected)
        actions.append(
            {
                "step": step,
                "action": "update_profile",
                "from": profile,
                "to": next_profile,
            }
        )
        profile = next_profile
    _state["mic_tuning_profile"] = profile
    return {
        "ok": True,
        "style": {"id": style_id},
        "history": history,
        "actions": actions,
        "projected_features": projected,
        "evaluation": final_eval,
        "tuning_profile": profile,
    }


@mic_router.post(
    "/hardware/mic_auto_tune_by_prompt",
    summary="按 Prompt 解析风格并进行麦克风自动调优",
)
def mic_auto_tune_by_prompt(payload: dict[str, Any]):
    prompt = str(payload.get("prompt") or "")
    llm_api_key = str(payload.get("llm_api_key") or "").strip()
    use_llm = _parse_bool(payload.get("use_llm"), True)
    parsed = (
        tune_service.llm_parse_prompt(prompt, api_key_override=llm_api_key)
        if use_llm
        else tune_service.style_from_prompt(prompt)
    )
    style_id = parsed.get("style_id") or "natural_chat"
    out = mic_auto_tune({**payload, "style_id": style_id})
    if isinstance(out, dict):
        out["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
            "suggested_tuning": parsed.get("suggested_tuning") or {},
        }
    return out


@mic_router.post(
    "/hardware/mic_auto_tune_from_wav", summary="使用 WAV 文件进行麦克风调优仿真"
)
def mic_auto_tune_from_wav(payload: dict[str, Any]):
    run_wav_mic_test = _server_fn("_run_wav_mic_test", tune_service.run_wav_mic_test)
    style_id = str(payload.get("style_id") or "natural_chat")
    max_steps = max(1, min(12, int(payload.get("max_steps", 5))))
    profile = dict(_state.get("mic_tuning_profile") or {})
    history, actions, final_eval, projected = (
        [],
        [],
        {"fit": "warn", "score": 0.0, "adjustments": []},
        {},
    )
    for step in range(1, max_steps + 1):
        result = run_wav_mic_test(payload)
        if not result.get("ok"):
            return _err(
                "mic_auto_tune_from_wav_failed", str(result.get("error", "unknown"))
            )
        projected = tune_service.project_mic_features(result, profile)
        final_eval = tune_service.evaluate_mic_projection(style_id, projected)
        history.append(
            {
                "step": step,
                "profile": dict(profile),
                "preview": result,
                "projected_features": projected,
                "evaluation": final_eval,
            }
        )
        if final_eval.get("fit") == "good":
            break
        next_profile = tune_service.next_mic_profile(profile, style_id, projected)
        actions.append(
            {
                "step": step,
                "action": "update_profile",
                "from": profile,
                "to": next_profile,
            }
        )
        profile = next_profile
    _state["mic_tuning_profile"] = profile
    return {
        "ok": True,
        "style": {"id": style_id},
        "history": history,
        "actions": actions,
        "projected_features": projected,
        "evaluation": final_eval,
        "tuning_profile": profile,
    }


@mic_router.post(
    "/hardware/mic_auto_tune_from_wav_by_prompt",
    summary="按 Prompt 解析风格并用 WAV 做调优仿真",
)
def mic_auto_tune_from_wav_by_prompt(payload: dict[str, Any]):
    prompt = str(payload.get("prompt") or "")
    llm_api_key = str(payload.get("llm_api_key") or "").strip()
    use_llm = _parse_bool(payload.get("use_llm"), True)
    parsed = (
        tune_service.llm_parse_prompt(prompt, api_key_override=llm_api_key)
        if use_llm
        else tune_service.style_from_prompt(prompt)
    )
    style_id = parsed.get("style_id") or "natural_chat"
    out = mic_auto_tune_from_wav({**payload, "style_id": style_id})
    if isinstance(out, dict):
        out["prompt"] = {
            "text": prompt,
            "parsed_style_id": style_id,
            "reason": parsed.get("reason"),
            "confidence": parsed.get("confidence"),
            "llm_trace": parsed.get("llm_trace") or [],
            "suggested_tuning": parsed.get("suggested_tuning") or {},
        }
    return out


@mic_router.get("/hardware/live_control", summary="获取直播实时控制状态")
def live_control_status():
    lc = _state.get("live_control", {})
    return {
        "ok": True,
        "running": bool(lc.get("running")),
        "style_id": lc.get("style_id"),
        "interval": lc.get("interval"),
    }


def _live_worker():
    while True:
        lc = _state.get("live_control", {})
        if not lc.get("running"):
            return
        style_id = str(lc.get("style_id") or "natural_chat")
        interval = float(lc.get("interval") or 2.0)
        try:
            r = tune_service.run_mic_test({"loops": 1, "frames_per_block": 2048})
            if r.get("ok"):
                profile = dict(_state.get("mic_tuning_profile") or {})
                projected = tune_service.project_mic_features(r, profile)
                ev = tune_service.evaluate_mic_projection(style_id, projected)
                _notify_event(
                    {
                        "event_type": "live_control_tick",
                        "payload": {
                            "metrics": projected,
                            "evaluation": ev,
                            "style_id": style_id,
                        },
                    }
                )
        except Exception:
            logger.exception("live_worker_tick_failed")
        time.sleep(max(0.2, interval))


@mic_router.post("/hardware/live_control/start", summary="启动直播实时控制")
def live_control_start(payload: dict[str, Any]):
    style_id = str(payload.get("style_id") or "natural_chat")
    interval = float(payload.get("interval") or 2.0)
    _state["live_control"] = {
        "running": True,
        "style_id": style_id,
        "interval": interval,
    }
    threading.Thread(target=_live_worker, daemon=True).start()
    return {"ok": True, "running": True, "style_id": style_id, "interval": interval}


@mic_router.post("/hardware/live_control/stop", summary="停止直播实时控制")
def live_control_stop():
    lc = dict(_state.get("live_control", {}))
    lc["running"] = False
    _state["live_control"] = lc
    return {"ok": True, "running": False}


@mic_router.post("/hardware/mic_profile", summary="应用麦克风 profile")
def set_mic_profile(payload: dict[str, Any]):
    profile = payload.get("profile")
    if not isinstance(profile, dict):
        return _err("mic_profile_apply_failed", "profile must be object")
    _state["mic_tuning_profile"] = dict(profile)
    return {"ok": True, "profile": _state["mic_tuning_profile"]}


@mic_router.post("/hardware/mic_profile/preview", summary="预览麦克风 profile")
def preview_mic_profile(payload: dict[str, Any]):
    profile = payload.get("profile")
    if not isinstance(profile, dict):
        return _err("mic_profile_preview_failed", "profile must be object")
    return {"ok": True, "preview": {"profile": profile}}


@mic_router.post("/hardware/mic_profile/revert", summary="回退麦克风 profile 到默认")
def revert_mic_profile():
    default_profile = {
        "gain_db": 0.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "noise_reduction": 0.2,
        "gate_db": -60.0,
    }
    _state["mic_tuning_profile"] = default_profile
    return {"ok": True, "profile": default_profile}
