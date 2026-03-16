from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from typing import Any, Callable, cast

from audio_agent.api.tune import llm_adapter
from audio_agent.api.tune.prompt_parser import (
    style_from_prompt as parse_style_from_prompt,
)

JsonDict = dict[str, Any]
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]


def run_audio_tune(
    *,
    upload_file,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    logger,
) -> JsonDict:
    # 注意：这里仍是占位实现（stub），并未接入真实 orchestrator/LLM 调优链路。
    # 为避免调用方误判“已走大模型”，显式输出 debug 字段。
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "mode_requested": str(mode or "agent"),
        "mode_resolved": "agent",
        "max_steps": int(max_steps),
        "min_step_ms": int(min_step_ms),
        "prompt": str(prompt or ""),
        "use_llm": str(use_llm or "true"),
        "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        "filename": getattr(upload_file, "filename", "upload.wav"),
        "history": [],
        "actions": [],
        "final_profile": {
            "gain_db": 0.0,
            "compressor_ratio": 2.0,
            "compressor_threshold_db": -18.0,
            "eq_low_db": 0.0,
            "eq_presence_db": 0.0,
        },
        "agent_debug": {
            "pipeline": "stub",
            "llm_invoked": False,
            "reason": "tuning_llm.run_audio_tune is stub and not wired to orchestrator",
        },
    }


def _as_json_dict(value: Any) -> JsonDict | None:
    if isinstance(value, dict):
        return cast(JsonDict, value)
    return None


def _as_json_list(value: Any) -> list[Any] | None:
    if isinstance(value, list):
        return cast(list[Any], value)
    return None


def _llm_parse_trace(
    *,
    attempted: bool,
    source: str,
    reason: str,
    model_name: str,
    api_url: str,
    elapsed_ms: float,
    error: str | None = None,
) -> JsonDict:
    trace: JsonDict = {
        "stage": "llm_parse",
        "provider": "openai_compatible",
        "attempted": attempted,
        "source": source,
        "reason": reason,
        "elapsed_ms": elapsed_ms,
        "model": model_name,
        "api_url": api_url,
    }
    if error is not None:
        trace["error"] = error
    return trace


def _style_fallback_with_trace(
    *,
    prompt: str,
    reason: str,
    model_name: str,
    api_url: str,
    attempted: bool,
    elapsed_ms: float,
    error: str | None = None,
) -> dict[str, Any]:
    fallback = parse_style_from_prompt(prompt)
    fallback["llm_trace"] = [
        _llm_parse_trace(
            attempted=attempted,
            source="keyword_fallback",
            reason=reason,
            model_name=model_name,
            api_url=api_url,
            elapsed_ms=elapsed_ms,
            error=error,
        )
    ]
    return fallback


def _parse_openai_style_response(raw: str) -> JsonDict | None:
    try:
        data = _as_json_dict(json.loads(raw))
        if data is None:
            return None

        choices = _as_json_list(data.get("choices"))
        if not choices:
            return None

        first = _as_json_dict(choices[0])
        if first is None:
            return None

        message = _as_json_dict(first.get("message"))
        if message is None:
            return None

        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            return None

        inner = _as_json_dict(json.loads(content))
        return inner
    except Exception:
        return None


def _build_llm_parse_success(
    *,
    prompt: str,
    parsed: JsonDict,
    model_name: str,
    api_url: str,
    elapsed_ms: float,
) -> JsonDict:
    fallback_style_id = parse_style_from_prompt(prompt).get("style_id")
    parsed_style_id = parsed.get("parsed_style_id")
    style_id_raw = parsed_style_id if parsed_style_id else parsed.get("style_id")
    style_id = style_id_raw if style_id_raw else fallback_style_id

    confidence = float(parsed.get("confidence") or 0.0)
    reason_raw = parsed.get("reason")
    reason = str(reason_raw) if reason_raw else "llm_parsed"

    matched_raw = parsed.get("matched")
    matched = _as_json_list(matched_raw) or []

    scores_raw = parsed.get("scores")
    scores = _as_json_dict(scores_raw) or {}

    suggested_raw = _as_json_dict(parsed.get("suggested_tuning"))
    if suggested_raw is None:
        suggested_raw = _as_json_dict(parsed.get("suggested"))
    suggested = suggested_raw or {}

    return {
        "style_id": style_id,
        "confidence": max(0.0, min(1.0, confidence)),
        "matched": matched,
        "scores": scores,
        "reason": reason,
        "suggested_tuning": suggested,
        "llm_trace": [
            _llm_parse_trace(
                attempted=True,
                source="llm",
                reason="llm_success",
                model_name=model_name,
                api_url=api_url,
                elapsed_ms=elapsed_ms,
            )
        ],
    }


def llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> JsonDict:
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )
    if not api_key or not prompt.strip():
        return _style_fallback_with_trace(
            prompt=prompt,
            reason="missing_api_key_or_empty_prompt",
            model_name=model_name,
            api_url=api_url,
            attempted=False,
            elapsed_ms=0.0,
        )

    system_msg = (
        "You are an assistant that maps free-text audio style prompts to a known set of"
        " style IDs: natural_chat, clear_bright, warm_close, radio_host."
        " Respond with JSON only with keys: parsed_style_id, confidence (0-1), reason,"
        " matched (list of keywords you matched), scores (map of style->score),"
        " optional suggested_tuning (gain_db, eq_low_db, eq_presence_db, compressor_ratio, compressor_threshold_db, noise_reduction, gate_db)."
    )
    user_msg = f"Prompt: {prompt}\n\nReturn the JSON object only."

    payload: JsonDict = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    started = time.perf_counter()
    try:
        req = urllib.request.Request(
            api_url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8")
            parsed = _parse_openai_style_response(raw)

        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        if not isinstance(parsed, dict):
            return _style_fallback_with_trace(
                prompt=prompt,
                reason="llm_content_not_json",
                model_name=model_name,
                api_url=api_url,
                attempted=True,
                elapsed_ms=elapsed_ms,
            )

        return _build_llm_parse_success(
            prompt=prompt,
            parsed=parsed,
            model_name=model_name,
            api_url=api_url,
            elapsed_ms=elapsed_ms,
        )
    except urllib.error.HTTPError as exc:
        return _style_fallback_with_trace(
            prompt=prompt,
            reason="llm_http_error",
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error=str(exc),
        )
    except Exception as exc:
        return _style_fallback_with_trace(
            prompt=prompt,
            reason="llm_exception",
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            error=str(exc),
        )


def _emit_ab_judge_started(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    mime_type: str,
    prompt: str,
) -> None:
    notify_fn(
        {
            "event_type": "ab_judge_started",
            "request_id": request_id,
            "trace_id": trace_id,
            "source": "api.server",
            "payload": {
                "mime_type": mime_type,
                "prompt_len": len(prompt),
            },
        }
    )


def _emit_ab_judge_completed(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    payload: JsonDict,
) -> None:
    notify_fn(
        {
            "event_type": "ab_judge_completed",
            "request_id": request_id,
            "trace_id": trace_id,
            "source": "api.server",
            "payload": payload,
        }
    )


def _ab_judge_error_code(message: str) -> str:
    if message.startswith("ab_judge_missing_api_key"):
        return "ab_judge_missing_api_key"
    if message.startswith("ab_judge_gateway_error"):
        return "ab_judge_gateway_error"
    if message.startswith("ab_judge_http_error"):
        return "ab_judge_http_error"
    if message.startswith("ab_judge_network_error"):
        return "ab_judge_network_error"
    if message.startswith("ab_judge_parse_failed"):
        return "ab_judge_parse_failed"
    return "ab_judge_failed"


def _build_ab_judge_success_response(
    *,
    judge: JsonDict,
    request_id: str,
    trace_id: str,
) -> JsonDict:
    winner = str(judge.get("winner") or "tie")
    confidence = float(judge.get("confidence") or 0.0)
    reason = str(judge.get("reason") or "")
    scores = judge.get("scores") or {"before": 0.0, "after": 0.0}
    elapsed_ms = float(judge.get("elapsed_ms") or 0.0)
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "winner": winner,
        "confidence": confidence,
        "reason": reason,
        "scores": scores,
        "elapsed_ms": elapsed_ms,
        "model": judge.get("model"),
        "api_url": judge.get("api_url"),
    }


def make_ab_judge_result(
    *,
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn: NotifyFn,
    err_builder: ErrBuilderFn,
) -> JsonDict:
    import base64

    if not str(prompt or "").strip() or not before_bytes or not after_bytes:
        return err_builder(
            code="ab_judge_invalid_request",
            message="ab_judge_invalid_request: prompt and audio files are required",
            request_id=request_id,
            trace_id=trace_id,
        )

    before_b64 = base64.b64encode(before_bytes).decode("ascii")
    after_b64 = base64.b64encode(after_bytes).decode("ascii")

    _emit_ab_judge_started(
        notify_fn=notify_fn,
        request_id=request_id,
        trace_id=trace_id,
        mime_type=mime_type,
        prompt=prompt,
    )

    try:
        judge = llm_adapter.llm_ab_judge_audio_pair(
            prompt=prompt,
            before_audio_base64=before_b64,
            after_audio_base64=after_b64,
            mime_type=str(mime_type or "audio/wav").strip() or "audio/wav",
            api_key_override=(str(llm_api_key or "").strip() or None),
        )
        out = _build_ab_judge_success_response(
            judge=judge,
            request_id=request_id,
            trace_id=trace_id,
        )
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "ok": True,
                "winner": out["winner"],
                "confidence": out["confidence"],
                "elapsed_ms": out["elapsed_ms"],
            },
        )
        return out
    except Exception as exc:
        message = str(exc)
        code = _ab_judge_error_code(message)
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={"ok": False, "error_code": code, "error": message},
        )
        return err_builder(code=code, message=message, request_id=request_id, trace_id=trace_id)
