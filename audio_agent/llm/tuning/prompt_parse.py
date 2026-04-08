# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/llm/tuning/prompt_parse.py
from __future__ import annotations

# flake8: noqa: E501
# ruff: noqa: E501

import json
import os
import time
import urllib.error
from typing import Any, Callable, cast

import audio_agent.llm as llm_api

JsonDict = dict[str, Any]


def _as_json_dict(value: Any) -> JsonDict | None:
    """执行 `_as_json_dict` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, dict):
        return cast(JsonDict, value)
    return None


def _as_json_list(value: Any) -> list[Any] | None:
    """执行 `_as_json_list` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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
    """执行 `_llm_parse_trace` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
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
    parse_style_from_prompt_fn: Callable[[str], dict[str, Any]],
    error: str | None = None,
) -> dict[str, Any]:
    """执行 `_style_fallback_with_trace` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    fallback = parse_style_from_prompt_fn(prompt)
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


def _build_llm_parse_success(
    *,
    prompt: str,
    parsed: JsonDict,
    model_name: str,
    api_url: str,
    elapsed_ms: float,
    parse_style_from_prompt_fn: Callable[[str], dict[str, Any]],
) -> JsonDict:
    """执行 `_build_llm_parse_success` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    fallback_style_id = parse_style_from_prompt_fn(prompt).get("style_id")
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


def _mask_api_key_for_log(api_key: str, min_len: int) -> str:
    """执行 `_mask_api_key_for_log` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        api_key (Any): 参数说明。
        min_len (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    key = str(api_key or "")
    if len(key) <= int(min_len):
        return "***"
    return f"{key[:4]}...{key[-4:]}"


def run_llm_parse_prompt(
    *,
    prompt: str,
    api_key_override: str | None,
    parse_style_from_prompt_fn: Callable[[str], dict[str, Any]],
    current_trace_ids_fn: Callable[[], tuple[str, str]],
    trace_span_fn: Callable[..., Any],
    trace_emit_fn: Callable[..., None],
    log_info_fn: Callable[..., None],
    log_warning_fn: Callable[..., None],
    span_root: str,
    span_http: str,
    span_parse_response: str,
    api_key_mask_min_len: int,
) -> JsonDict:
    """运行llm parse prompt。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    model_name = os.environ.get("LLM_MODEL", "Gemini-2.5-pro")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    ).strip()
    response_api_url = os.environ.get("LLM_API_Response", "").strip()

    req_id, trc_id = current_trace_ids_fn()
    root_span = span_root

    with trace_span_fn(
        request_id=req_id,
        trace_id=trc_id,
        root_span=root_span,
        span=root_span,
        kind="service",
        io_in={
            "prompt_len": len(str(prompt or "").strip()),
            "api_url": api_url,
            "model": model_name,
        },
    ):
        if not api_key or not prompt.strip():
            out = _style_fallback_with_trace(
                prompt=prompt,
                reason="missing_api_key_or_empty_prompt",
                model_name=model_name,
                api_url=api_url,
                attempted=False,
                elapsed_ms=0.0,
                parse_style_from_prompt_fn=parse_style_from_prompt_fn,
            )
            trace_emit_fn(
                request_id=req_id,
                trace_id=trc_id,
                root_span=root_span,
                span=root_span,
                stage="summary",
                status="ok",
                kind="summary",
                fields={"fallback_reason": "missing_api_key_or_empty_prompt"},
                io={
                    "out": {
                        "style_id": out.get("style_id"),
                        "confidence": out.get("confidence"),
                    }
                },
            )
            return out

        system_msg = (
            "You are an assistant that maps free-text audio style prompts "
            "to a known set of style IDs: natural_chat, clear_bright, "
            "warm_close, radio_host. Respond with JSON only with keys: "
            "parsed_style_id, confidence (0-1),"
            " reason, matched (list of keywords you matched),"
            " scores (map of style->score), optional suggested_tuning"
            " (gain_db, eq_low_db, eq_presence_db, compressor_ratio,"
            " compressor_threshold_db, noise_reduction, gate_db)."
        )
        user_msg = f"Prompt: {prompt}\n\nReturn the JSON object only."
        headers = {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        }

        attempts: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()

        def _add_attempt(style: str, url: str) -> None:
            """执行 `_add_attempt` 相关逻辑。自动生成注释，请校验并补充。
            
            Args:
                style (Any): 参数说明。
                url (Any): 参数说明。
            
            Returns:
                None: 无返回值。
            """
            cleaned_url = str(url or "").strip()
            if not cleaned_url:
                return
            key = (style, cleaned_url)
            if key in seen:
                return
            seen.add(key)
            attempts.append(key)

        primary_style = llm_api.infer_api_style_from_url(api_url)
        _add_attempt(primary_style, api_url)
        if response_api_url:
            _add_attempt("responses", response_api_url)
        if "/chat/completions" not in api_url.lower():
            _add_attempt(
                "chat_completions",
                "https://modelservice.jdcloud.com/v1/chat/completions",
            )

        log_info_fn(
            "llm_parse_prompt_request_plan model=%s api_key=%s attempts=%s",
            model_name,
            _mask_api_key_for_log(api_key, api_key_mask_min_len),
            attempts,
        )

        started = time.perf_counter()
        last_error: str | None = None
        last_error_code = "llm_http_error"

        for idx, (style, url) in enumerate(attempts, start=1):
            payload = llm_api.build_prompt_parse_payload(
                style=style,
                model_name=model_name,
                system_msg=system_msg,
                user_msg=user_msg,
            )
            attempt_id = f"{idx}/{len(attempts)}:{style}"
            log_info_fn(
                ("llm_parse_prompt_attempt_start " "attempt_id=%s url=%s payload=%s"),
                attempt_id,
                url,
                json.dumps(payload, ensure_ascii=False),
            )

            raw = ""
            try:
                with trace_span_fn(
                    request_id=req_id,
                    trace_id=trc_id,
                    root_span=root_span,
                    span=span_http,
                    parent_span=root_span,
                    kind="external_call",
                    io_in={
                        "api_url": url,
                        "model": model_name,
                        "style": style,
                        "attempt_id": attempt_id,
                    },
                ):
                    raw = llm_api.post_json(
                        api_url=url,
                        body=payload,
                        headers=headers,
                        timeout=15,
                    )

                log_info_fn(
                    ("llm_parse_prompt_attempt_success " "attempt_id=%s url=%s raw=%s"),
                    attempt_id,
                    url,
                    raw,
                )

                with trace_span_fn(
                    request_id=req_id,
                    trace_id=trc_id,
                    root_span=root_span,
                    span=span_parse_response,
                    parent_span=root_span,
                    kind="compute",
                ):
                    parsed = llm_api.parse_openai_style_response(raw)

                elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
                if not isinstance(parsed, dict):
                    last_error = "llm_content_not_json"
                    last_error_code = "llm_content_not_json"
                    log_warning_fn(
                        "llm_parse_prompt_attempt_parse_failed attempt_id=%s"
                        " url=%s reason=llm_content_not_json continue=%s",
                        attempt_id,
                        url,
                        idx < len(attempts),
                    )
                    if idx < len(attempts):
                        continue
                    out = _style_fallback_with_trace(
                        prompt=prompt,
                        reason="llm_content_not_json",
                        model_name=model_name,
                        api_url=url,
                        attempted=True,
                        elapsed_ms=elapsed_ms,
                        parse_style_from_prompt_fn=parse_style_from_prompt_fn,
                    )
                    trace_emit_fn(
                        request_id=req_id,
                        trace_id=trc_id,
                        root_span=root_span,
                        span=root_span,
                        stage="summary",
                        status="ok",
                        kind="summary",
                        fields={"fallback_reason": "llm_content_not_json"},
                        io={
                            "out": {
                                "style_id": out.get("style_id"),
                                "confidence": out.get("confidence"),
                            }
                        },
                    )
                    return out

                out = _build_llm_parse_success(
                    prompt=prompt,
                    parsed=parsed,
                    model_name=model_name,
                    api_url=url,
                    elapsed_ms=elapsed_ms,
                    parse_style_from_prompt_fn=parse_style_from_prompt_fn,
                )
                trace_emit_fn(
                    request_id=req_id,
                    trace_id=trc_id,
                    root_span=root_span,
                    span=root_span,
                    stage="summary",
                    status="ok",
                    kind="summary",
                    io={
                        "out": {
                            "style_id": out.get("style_id"),
                            "confidence": out.get("confidence"),
                        }
                    },
                )
                return out

            except urllib.error.HTTPError as exc:
                error_body = llm_api.http_error_body_preview(exc)
                last_error = str(exc)
                last_error_code = "llm_http_error"
                log_warning_fn(
                    "llm_parse_prompt_attempt_http_error attempt_id=%s url=%s"
                    " status=%s body=%s continue=%s",
                    attempt_id,
                    url,
                    getattr(exc, "code", None),
                    error_body,
                    idx < len(attempts),
                )
                if idx < len(attempts):
                    continue
            except Exception as exc:
                last_error = str(exc)
                last_error_code = "llm_exception"
                log_warning_fn(
                    "llm_parse_prompt_attempt_exception attempt_id=%s url=%s"
                    " error=%s continue=%s",
                    attempt_id,
                    url,
                    str(exc),
                    idx < len(attempts),
                )
                if idx < len(attempts):
                    continue

        out = _style_fallback_with_trace(
            prompt=prompt,
            reason=last_error_code,
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            elapsed_ms=round((time.perf_counter() - started) * 1000.0, 2),
            parse_style_from_prompt_fn=parse_style_from_prompt_fn,
            error=last_error or last_error_code,
        )
        trace_emit_fn(
            request_id=req_id,
            trace_id=trc_id,
            root_span=root_span,
            span=root_span,
            stage="summary",
            status="error",
            kind="summary",
            fields={
                "error": last_error or last_error_code,
                "fallback_reason": last_error_code,
            },
            io={
                "out": {
                    "style_id": out.get("style_id"),
                    "confidence": out.get("confidence"),
                }
            },
        )
        return out
