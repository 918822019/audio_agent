from __future__ import annotations

from typing import Any, Callable
import base64
import json
import os
import random
import re
import socket
import subprocess
import time
import urllib.error
import urllib.request
import logging

from audio_agent.api import events as api_events
from audio_agent.api.services.error_utils import normalize_error_code
from audio_agent.api.tune.profile_optimizer import normalize_agent_profile


class AbJudgeError(RuntimeError):
    """自定义异常：A/B 判定调用最终失败时抛出。"""

    def __init__(
        self, message: str, *, code: str | None = None, preview: str | None = None
    ):
        super().__init__(message)
        self.code = normalize_error_code(code)
        self.preview = preview


logger = logging.getLogger("audio_agent.api.tune.llm_adapter")


def _current_trace_ids() -> tuple[str, str]:
    try:
        req_id, trc_id = api_events.get_trace_context()
        return str(req_id or "-"), str(trc_id or "-")
    except Exception:
        return "-", "-"


def _log_info(msg: str, *args: Any) -> None:
    req_id, trc_id = _current_trace_ids()
    logger.info(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def _log_warning(msg: str, *args: Any) -> None:
    req_id, trc_id = _current_trace_ids()
    logger.warning(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def _log_debug(msg: str, *args: Any) -> None:
    req_id, trc_id = _current_trace_ids()
    logger.debug(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def _log_exception(msg: str, *args: Any) -> None:
    req_id, trc_id = _current_trace_ids()
    logger.exception(msg, *args, extra={"request_id": req_id, "trace_id": trc_id})


def maybe_load_env_file() -> None:
    if os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY"):
        return
    try:
        from pathlib import Path

        here = Path(__file__).resolve()
        for parent in [here.parent] + list(here.parents):
            env_path = parent / ".env"
            if not env_path.exists():
                continue
            for raw_line in env_path.read_text(encoding="utf-8").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                key, value = line.split("=", 1)
                key = key.strip()
                value = value.strip().strip('"').strip("'")
                if key and value and not os.environ.get(key):
                    os.environ[key] = value
            return
    except Exception:
        return


def extract_first_json_object(text: str) -> str | None:
    depth = 0
    start = -1
    in_string = False
    escaped = False

    for idx, ch in enumerate(text):
        if in_string:
            if escaped:
                escaped = False
                continue
            if ch == "\\":
                escaped = True
                continue
            if ch == '"':
                in_string = False
            continue

        if ch == '"':
            in_string = True
            continue
        if ch == "{":
            if depth == 0:
                start = idx
            depth += 1
            continue
        if ch == "}":
            if depth > 0:
                depth -= 1
                if depth == 0 and start >= 0:
                    return text[start : idx + 1]
    return None


def extract_last_json_object(text: str) -> str | None:
    depth = 0
    end = -1
    in_string = False

    for idx in range(len(text) - 1, -1, -1):
        ch = text[idx]
        if ch == "}" and not in_string:
            if depth == 0:
                end = idx
            depth += 1
        elif ch == "{" and not in_string:
            if depth > 0:
                depth -= 1
                if depth == 0 and end >= 0:
                    candidate = text[idx : end + 1]
                    try:
                        parsed = json.loads(candidate)
                        if isinstance(parsed, dict):
                            return candidate
                    except Exception:
                        pass
                    end = -1
    return None


def parse_llm_json_object(content: str) -> dict[str, Any]:
    text = str(content or "").strip()
    if not text:
        raise ValueError("empty_llm_content")

    candidates: list[str] = [text]
    fenced = re.findall(
        r"```(?:json)?\s*(.*?)```", text, flags=re.IGNORECASE | re.DOTALL
    )
    candidates.extend(seg.strip() for seg in fenced if seg and seg.strip())

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass

        extracted = extract_first_json_object(candidate) or extract_last_json_object(
            candidate
        )
        if not extracted:
            continue
        try:
            parsed = json.loads(extracted)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue

    raise ValueError("llm_content_not_json_object")


def parse_llm_profile_from_text(content: str) -> dict[str, Any]:
    text = str(content or "")
    if not text.strip():
        raise ValueError("empty_llm_content")

    thought = ""
    args: dict[str, Any] = {}
    kv = {
        "gain_db",
        "compressor_ratio",
        "compressor_threshold_db",
        "eq_low_db",
        "eq_presence_db",
    }

    for raw in text.splitlines():
        line = str(raw).strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        key = k.strip().lower()
        val = v.strip()

        if key == "thought":
            thought = val
            continue
        if key in kv:
            try:
                args[key] = float(val)
            except Exception:
                continue

    out: dict[str, Any] = dict(args)
    out["args"] = dict(args)
    if thought:
        out["thought"] = thought
    if args:
        out["tool"] = "adjust_all"
    return out


def extract_llm_message_content(response_text: str) -> str:
    text = str(response_text or "").strip()
    if not text:
        raise ValueError("empty_llm_http_body")

    try:
        raw = json.loads(text)
    except Exception:
        return text

    if not isinstance(raw, dict):
        return text

    def _extract_text_from_any(value: Any) -> str | None:
        if isinstance(value, str):
            s = value.strip()
            return s or None
        if isinstance(value, list):
            for item in value:
                txt = _extract_text_from_any(item)
                if txt:
                    return txt
            return None
        if isinstance(value, dict):
            for key in (
                "text",
                "content",
                "value",
                "output_text",
                "message",
                "reasoning_content",
                "parts",
            ):
                if key in value:
                    txt = _extract_text_from_any(value.get(key))
                    if txt:
                        return txt
            return None
        return None

    choices = raw.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message") if isinstance(first, dict) else None
        if isinstance(message, dict):
            content = message.get("content")
            txt = _extract_text_from_any(content)
            if txt:
                return txt
        maybe_text = first.get("text") if isinstance(first, dict) else None
        if isinstance(maybe_text, str) and maybe_text.strip():
            return maybe_text

    output = raw.get("output")
    if isinstance(output, list) and output:
        for item in output:
            if not isinstance(item, dict):
                continue
            content = item.get("content")
            txt = _extract_text_from_any(content)
            if txt:
                return txt

    output_text = raw.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    # Google Gemini 原生格式：candidates[0].content.parts[].text
    candidates = raw.get("candidates")
    if isinstance(candidates, list) and candidates:
        first_cand = candidates[0] if isinstance(candidates[0], dict) else {}
        cand_content = first_cand.get("content")
        if isinstance(cand_content, dict):
            txt = _extract_text_from_any(cand_content.get("parts"))
            if txt:
                return txt

    return json.dumps(raw, ensure_ascii=False)


def _sanitize_thought_short(text: str, max_len: int = 120) -> str:
    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if not s:
        return "LLM 已返回，但未提供有效推理。"
    if len(s) > max_len:
        return s[: max_len - 1] + "…"
    return s


def _elapsed_ms(started: float) -> float:
    return round((time.perf_counter() - started) * 1000.0, 2)


def _http_error_body_preview(exc: urllib.error.HTTPError, limit: int = 800) -> str:
    try:
        body = exc.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
    body = re.sub(r"\s+", " ", str(body or "")).strip()
    if len(body) > limit:
        return body[: limit - 1] + "…"
    return body


def _numeric_fallback_result(
    *,
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    prompt_text: str,
    prompt_feedback: str,
    numeric_step_fn,
    thought: str,
    started: float,
    error_code: str,
    attempt_trace: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    fallback = numeric_step_fn(profile, features, target_center_db)
    fallback, hint_note = _apply_prompt_feedback_numeric_hint(
        fallback,
        prompt_text=prompt_text,
        prompt_feedback=prompt_feedback,
    )
    if hint_note:
        thought = f"{thought} 已结合Prompt/反馈做保守数值修正：{hint_note}"
    out = {
        "next_profile": fallback,
        "thought": thought,
        "tool_name": "numeric",
        "tool_args": {},
        "llm_used": False,
        "elapsed_ms": _elapsed_ms(started),
        "error_code": str(error_code),
    }
    if attempt_trace:
        out["attempt_trace"] = attempt_trace
    return out


def _apply_prompt_feedback_numeric_hint(
    profile: dict[str, float],
    *,
    prompt_text: str,
    prompt_feedback: str,
) -> tuple[dict[str, float], str]:
    combined = (
        f"{str(prompt_text or '').strip()}\n{str(prompt_feedback or '').strip()}"
    ).lower()
    next_profile = dict(profile or {})
    notes: list[str] = []

    def _adj(key: str, delta: float, note: str) -> None:
        next_profile[key] = float(next_profile.get(key, 0.0)) + float(delta)
        notes.append(note)

    if any(token in combined for token in ("御姐", "贴耳", "磁性", "压迫感")):
        _adj("eq_presence_db", 0.35, "presence +0.35")
        _adj("gain_db", 0.15, "gain +0.15")

    if any(token in combined for token in ("清晰", "通透", "presence", "clarity")):
        _adj("eq_presence_db", 0.3, "presence +0.3")

    if any(token in combined for token in ("温暖", "厚重", "warm", "厚实")):
        _adj("eq_low_db", 0.25, "low +0.25")

    if any(token in combined for token in ("自然", "natural", "不要太重")):
        _adj("compressor_ratio", -0.1, "ratio -0.1")

    if any(
        token in combined for token in ("muffled", "沉闷", "发闷", "隔纱", "隔了一层")
    ):
        _adj("eq_presence_db", 0.7, "presence +0.7")
        _adj("eq_low_db", -0.45, "low -0.45")
        _adj("compressor_ratio", -0.15, "ratio -0.15")
        _adj("compressor_threshold_db", 1.0, "threshold +1.0")

    if any(token in combined for token in ("刺耳", "太亮", "harsh", "thin", "过薄")):
        _adj("eq_presence_db", -0.6, "presence -0.6")
        _adj("eq_low_db", 0.3, "low +0.3")

    if any(token in combined for token in ("不够贴耳", "穿透力不足", "weak", "远")):
        _adj("gain_db", 0.2, "gain +0.2")
        _adj("eq_presence_db", 0.25, "presence +0.25")

    normalized = normalize_agent_profile(next_profile)
    if normalized == profile:
        return normalized, ""
    return normalized, "；".join(notes)


def _build_chat_completions_body(
    *,
    model_name: str,
    user_content: str,
    temperature: float,
    max_tokens: int,
) -> dict[str, Any]:
    return {
        "model": model_name,
        "messages": [
            {"role": "system", "content": "你是专业音频调音师，只输出 JSON。"},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }


def _build_responses_body(
    *,
    model_name: str,
    user_content: str,
    temperature: float,
    max_output_tokens: int,
) -> dict[str, Any]:
    return {
        "model": model_name,
        "input": [
            {
                "role": "system",
                "content": [
                    {"type": "text", "text": "你是专业音频调音师，只输出 JSON。"}
                ],
            },
            {
                "role": "user",
                "content": [{"type": "text", "text": user_content}],
            },
        ],
        "temperature": temperature,
        "max_output_tokens": max_output_tokens,
    }


def _post_json_with_retry(
    *,
    api_url: str,
    body: dict[str, Any],
    headers: dict[str, str],
    timeout: int,
    max_retries: int,
    backoff_base: float,
    max_backoff: float,
) -> str:
    encoded = json.dumps(body).encode("utf-8")
    attempt = 0
    while True:
        attempt += 1
        req = urllib.request.Request(
            api_url,
            data=encoded,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read().decode("utf-8", errors="replace")
        except urllib.error.HTTPError as exc:
            if getattr(exc, "code", None) == 429 and attempt < max_retries:
                wait = min(
                    backoff_base * (2 ** (attempt - 1)), max_backoff
                ) + random.uniform(0, 0.5)
                _log_warning(
                    "llm_retry_on_429 attempt=%s max_retries=%s wait_s=%.2f code=%s reason=%s",
                    attempt,
                    max_retries,
                    wait,
                    getattr(exc, "code", None),
                    str(exc),
                )
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, socket.timeout) as exc:
            if attempt < max_retries:
                wait = min(
                    backoff_base * (2 ** (attempt - 1)), max_backoff
                ) + random.uniform(0, 0.5)
                _log_warning(
                    "llm_retry_on_network_error attempt=%s max_retries=%s wait_s=%.2f error=%s",
                    attempt,
                    max_retries,
                    wait,
                    str(exc),
                )
                time.sleep(wait)
                continue
            raise


def _build_prompt_fallback_result(
    prompt: str,
    fallback_fn: Callable[[str], dict[str, Any]],
    reason: str,
    model_name: str,
    api_url: str,
    attempted: bool,
    source: str,
    trace_reason: str,
    started: float | None = None,
    error: Exception | None = None,
) -> dict[str, Any]:
    out = dict(fallback_fn(prompt))
    out["reason"] = reason
    trace = {
        "attempted": attempted,
        "source": source,
        "reason": trace_reason,
        "elapsed_ms": _elapsed_ms(started) if started is not None else 0.0,
        "model": model_name,
        "api_url": api_url,
    }
    if error is not None:
        trace["error"] = str(error)
    out["llm_trace"] = [trace]
    return out


def _resolve_prompt_style_id(
    parsed: dict[str, Any], style_target_center_db: dict[str, float] | None
) -> str:
    style_id = str(
        parsed.get("style_id") or parsed.get("parsed_style_id") or "natural_chat"
    )
    if style_target_center_db and style_id not in style_target_center_db:
        return "natural_chat"
    return style_id


def llm_parse_prompt(
    prompt: str,
    style_target_center_db: dict[str, float] | None = None,
    style_fallback_fn: Callable[[str], dict[str, Any]] | None = None,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    style_target_center_db = style_target_center_db or {}
    fallback_fn = style_fallback_fn or (
        lambda _p: {
            "style_id": "natural_chat",
            "confidence": 0.0,
            "reason": "keyword_fallback",
            "matched": [],
            "scores": {},
            "llm_trace": [],
        }
    )

    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = str(api_key_override or "").strip()
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )

    if not api_key or not str(prompt or "").strip():
        return _build_prompt_fallback_result(
            prompt=prompt,
            fallback_fn=fallback_fn,
            reason="missing_api_key_or_empty_prompt",
            model_name=model_name,
            api_url=api_url,
            attempted=False,
            source="keyword_fallback",
            trace_reason="missing_api_key_or_empty_prompt",
        )

    system_msg = (
        "Map prompt to one style_id from: natural_chat, clear_bright, warm_close, radio_host. "
        'Return JSON only: {"style_id":"...","confidence":0~1,"reason":"...","matched":[],"scores":{}}'
    )
    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": f"Prompt: {prompt}"},
        ],
        "temperature": 0.2,
        "max_tokens": 1024,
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
            raw = resp.read().decode("utf-8", errors="replace")
        content = extract_llm_message_content(raw)
        parsed = parse_llm_json_object(content)
        style_id = _resolve_prompt_style_id(parsed, style_target_center_db)
        return {
            "style_id": style_id,
            "confidence": float(parsed.get("confidence") or 0.0),
            "reason": str(parsed.get("reason") or "llm_parsed"),
            "matched": (
                parsed.get("matched") if isinstance(parsed.get("matched"), list) else []
            ),
            "scores": (
                parsed.get("scores") if isinstance(parsed.get("scores"), dict) else {}
            ),
            "llm_trace": [
                {
                    "attempted": True,
                    "source": "llm",
                    "reason": "llm_success",
                    "elapsed_ms": _elapsed_ms(started),
                    "model": model_name,
                    "api_url": api_url,
                }
            ],
        }
    except urllib.error.HTTPError as exc:
        return _build_prompt_fallback_result(
            prompt=prompt,
            fallback_fn=fallback_fn,
            reason="llm_http_error_fallback",
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            source="keyword_fallback",
            trace_reason="llm_http_error",
            started=started,
            error=exc,
        )
    except Exception as exc:
        return _build_prompt_fallback_result(
            prompt=prompt,
            fallback_fn=fallback_fn,
            reason="llm_exception_fallback",
            model_name=model_name,
            api_url=api_url,
            attempted=True,
            source="keyword_fallback",
            trace_reason="llm_exception",
            started=started,
            error=exc,
        )


def _resolve_llm_step_config(
    *,
    api_key_override: str | None,
    api_key: str | None,
    request_api_key: str | None,
    llm_api_key: str | None,
) -> dict[str, Any]:
    return {
        "model_name": os.environ.get("LLM_MODEL", "gpt-4o-mini"),
        "api_key_resolved": (
            str(api_key_override or "").strip()
            or str(api_key or "").strip()
            or str(request_api_key or "").strip()
            or str(llm_api_key or "").strip()
            or os.environ.get("OPENAI_API_KEY")
            or os.environ.get("LLM_API_KEY")
        ),
        "api_url": os.environ.get(
            "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
        ).strip(),
        "response_api_url": os.environ.get("LLM_API_Response", "").strip(),
        "timeout": int(os.environ.get("LLM_TIMEOUT", "120")),
        "temperature": float(os.environ.get("LLM_TEMPERATURE", "0.2")),
        "max_tokens": int(os.environ.get("LLM_MAX_TOKENS", "10240")),
        "max_retries": int(os.environ.get("LLM_MAX_RETRIES", "3")),
        "backoff_base": float(os.environ.get("LLM_RETRY_BACKOFF_BASE", "0.8")),
        "max_backoff": float(os.environ.get("LLM_RETRY_MAX_BACKOFF", "10.0")),
    }


def _build_llm_attempt_plan(
    api_url: str, response_api_url: str
) -> list[tuple[str, str]]:
    attempts: list[tuple[str, str]] = []
    seen: set[tuple[str, str]] = set()

    def _add_attempt(style: str, url: str) -> None:
        u = str(url or "").strip()
        if not u:
            return
        key = (style, u)
        if key in seen:
            return
        seen.add(key)
        attempts.append(key)

    def _to_base(url: str) -> str:
        base = re.sub(r"/chat/completions/?$", "", url, flags=re.IGNORECASE)
        base = re.sub(r"/messages/?$", "", base, flags=re.IGNORECASE)
        base = re.sub(r"/responses/?$", "", base, flags=re.IGNORECASE).rstrip("/")
        return base

    # 新顺序要求：
    # 1) /v1/chat/completions
    # 2) /v1/messages
    # 3) /v1/responses
    base_candidates: list[str] = []
    for raw in [api_url, response_api_url]:
        u = str(raw or "").strip()
        if not u:
            continue
        b = _to_base(u)
        if b:
            base_candidates.append(b)

    if not base_candidates:
        base_candidates.append("https://api.openai.com/v1")

    for base in base_candidates:
        _add_attempt("chat_completions", base + "/chat/completions")
        _add_attempt("responses", base + "/messages")
        _add_attempt("responses", base + "/responses")

    return attempts


def _build_llm_step_user_content(
    *,
    prompt_text: str,
    parsed_prompt: dict[str, Any],
    prompt_feedback: str,
    style_id: str,
    target_center_db: float,
    features: dict[str, Any],
    profile: dict[str, float],
    history: list[dict[str, Any]],
    agent_tools: dict[str, dict[str, Any]],
    eq_target: dict[str, float] | None = None,
) -> str:
    history_tail = history[-3:] if len(history) > 3 else history
    tools_desc = "\n".join(
        (
            f'- {name}: {info.get("description", "")}  参数: '
            f'{json.dumps(info.get("params", {}), ensure_ascii=False)}'
        )
        for name, info in (agent_tools or {}).items()
    )
    parsed_summary = {
        "style_id": parsed_prompt.get("style_id")
        or parsed_prompt.get("parsed_style_id"),
        "reason": parsed_prompt.get("reason"),
        "confidence": parsed_prompt.get("confidence"),
        "matched": parsed_prompt.get("matched") or [],
    }
    feedback_text = str(prompt_feedback or "").strip()

    # EQ 调参指引
    eq_guidance = ""
    if eq_target and isinstance(eq_target, dict):
        eq_low_t = eq_target.get("eq_low_db", 0.0)
        eq_pres_t = eq_target.get("eq_presence_db", 0.0)
        bands = features.get("bands", {})
        eq_guidance = (
            f"\nEQ 频段目标: eq_low_db={eq_low_t} (低频厚度), "
            f"eq_presence_db={eq_pres_t} (中高频存在感)\n"
            f"当前频段能量: {json.dumps(bands, ensure_ascii=False)}\n"
            "EQ 调参规则:\n"
            "  - bands['30-150Hz'] 相对 bands['150-500Hz'] 偏低 → 提高 eq_low_db\n"
            "  - bands['500-5000Hz'] 相对 bands['150-500Hz'] 偏低 → 提高 eq_presence_db\n"
            "  - 反之则降低对应 EQ 参数\n"
            "  - EQ 范围 [-6, 6]，每步建议变化 ≤ 2dB\n"
        )

    return (
        "你是音频调优 agent。你的任务不是只匹配粗粒度风格标签，"
        "而是持续逼近用户原始 prompt 描述的听感目标。\n"
        f"用户原始 Prompt: {prompt_text}\n"
        f"Prompt 解析摘要: {json.dumps(parsed_summary, ensure_ascii=False)}\n"
        f"上一轮外循环反馈: {feedback_text or '无，按当前 prompt 自主优化'}\n"
        f"目标风格(粗粒度参考): {style_id}\n"
        f"目标响度: {target_center_db} dBFS\n"
        f"当前音频特征: {json.dumps(features, ensure_ascii=False)}\n"
        f"当前 profile: {json.dumps(profile, ensure_ascii=False)}\n"
        f"历史记录: {json.dumps(history_tail, ensure_ascii=False)}\n"
        f"可用工具:\n{tools_desc}\n"
        f"{eq_guidance}"
        "调参原则: 如果 prompt 与 style_id 有冲突，以原始 prompt 的语义目标为准。\n"
        "若上一轮外循环反馈指出了问题，优先针对该问题修正当前参数。\n"
        '输出 JSON: {"thought":"...","tool":"...","args":{...}}'
    )


def llm_step_agent_profile(
    *,
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    style_id: str,
    history: list[dict[str, Any]],
    agent_tools: dict[str, dict[str, Any]],
    execute_tool_fn,
    numeric_step_fn,
    prompt_text: str = "",
    parsed_prompt: dict[str, Any] | None = None,
    prompt_feedback: str = "",
    api_key_override: str | None = None,
    api_key: str | None = None,
    request_api_key: str | None = None,
    llm_api_key: str | None = None,
    eq_target: dict[str, float] | None = None,
) -> dict[str, Any]:
    parsed_prompt = dict(parsed_prompt or {})
    maybe_load_env_file()
    cfg = _resolve_llm_step_config(
        api_key_override=api_key_override,
        api_key=api_key,
        request_api_key=request_api_key,
        llm_api_key=llm_api_key,
    )

    history_tail = history[-3:] if len(history) > 3 else history
    tools_count = len(agent_tools or {})
    has_api_key = bool(str(cfg["api_key_resolved"] or "").strip())

    _log_info(
        "llm_step_agent_profile_start model=%s api_url=%s response_api_url=%s timeout=%s temperature=%s max_tokens=%s max_retries=%s backoff_base=%.2f max_backoff=%.2f style_id=%s target_center_db=%s tools_count=%s history_len=%s history_tail_len=%s features_keys=%s profile_keys=%s has_api_key=%s",
        cfg["model_name"],
        cfg["api_url"],
        cfg["response_api_url"],
        cfg["timeout"],
        cfg["temperature"],
        cfg["max_tokens"],
        cfg["max_retries"],
        cfg["backoff_base"],
        cfg["max_backoff"],
        str(style_id),
        float(target_center_db),
        len(str(prompt_text or "").strip()),
        tools_count,
        len(history),
        len(history_tail),
        sorted(list(features.keys())),
        sorted(list(profile.keys())),
        has_api_key,
    )

    if not cfg["api_key_resolved"]:
        _log_warning(
            "llm_step_agent_profile_missing_api_key fallback=numeric error_code=llm_missing_api_key"
        )
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            prompt_text=prompt_text,
            prompt_feedback=prompt_feedback,
            numeric_step_fn=numeric_step_fn,
            thought="无 API Key，使用数值公式调参。",
            started=time.perf_counter(),
            error_code="llm_missing_api_key",
            attempt_trace=[],
        )

    user_content = _build_llm_step_user_content(
        prompt_text=prompt_text,
        parsed_prompt=parsed_prompt,
        prompt_feedback=prompt_feedback,
        style_id=style_id,
        target_center_db=target_center_db,
        features=features,
        profile=profile,
        history=history,
        agent_tools=agent_tools,
        eq_target=eq_target,
    )

    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {cfg['api_key_resolved']}",
    }
    started = time.perf_counter()
    attempts = _build_llm_attempt_plan(cfg["api_url"], cfg["response_api_url"])

    _log_debug("llm_step_agent_profile_request_plan attempts=%s", attempts)

    response_text = ""
    used_style = "chat_completions"
    used_url = cfg["api_url"]
    last_http_error: urllib.error.HTTPError | None = None
    last_non_http_exc: Exception | None = None
    attempt_trace: list[dict[str, Any]] = []

    for idx, (style, url) in enumerate(attempts, start=1):
        attempt_id = f"{idx}/{len(attempts)}:{style}"
        body = (
            _build_responses_body(
                model_name=cfg["model_name"],
                user_content=user_content,
                temperature=cfg["temperature"],
                max_output_tokens=cfg["max_tokens"],
            )
            if style == "responses"
            else _build_chat_completions_body(
                model_name=cfg["model_name"],
                user_content=user_content,
                temperature=cfg["temperature"],
                max_tokens=cfg["max_tokens"],
            )
        )

        _log_info(
            "llm_step_agent_profile_attempt start attempt_id=%s style=%s url=%s messages_or_input=%s user_content_chars=%s",
            attempt_id,
            style,
            url,
            "input" if style == "responses" else "messages",
            len(user_content),
        )

        trace_item: dict[str, Any] = {
            "attempt_id": attempt_id,
            "style": style,
            "url": url,
            "started_ms_from_step": _elapsed_ms(started),
        }

        try:
            response_text = _post_json_with_retry(
                api_url=url,
                body=body,
                headers=headers,
                timeout=cfg["timeout"],
                max_retries=cfg["max_retries"],
                backoff_base=cfg["backoff_base"],
                max_backoff=cfg["max_backoff"],
            )
            used_style = style
            used_url = url
            trace_item.update(
                {
                    "status": "success",
                    "elapsed_ms_from_step": _elapsed_ms(started),
                    "response_chars": len(str(response_text or "")),
                }
            )
            attempt_trace.append(trace_item)
            _log_info(
                "llm_step_agent_profile_attempt success attempt_id=%s style=%s elapsed_ms=%.2f response_chars=%s",
                attempt_id,
                style,
                _elapsed_ms(started),
                len(str(response_text or "")),
            )
            last_http_error = None
            last_non_http_exc = None
            break
        except urllib.error.HTTPError as exc:
            last_http_error = exc
            body_preview = _http_error_body_preview(exc)
            trace_item.update(
                {
                    "status": "http_error",
                    "code": getattr(exc, "code", None),
                    "reason": str(exc),
                    "error_body_preview": body_preview,
                    "elapsed_ms_from_step": _elapsed_ms(started),
                }
            )
            attempt_trace.append(trace_item)
            _log_warning(
                "llm_step_agent_profile_attempt http_error attempt_id=%s code=%s reason=%s body_preview=%s elapsed_ms=%.2f continue=%s",
                attempt_id,
                getattr(exc, "code", None),
                str(exc),
                body_preview,
                _elapsed_ms(started),
                idx < len(attempts),
            )
            if idx < len(attempts):
                continue
            raise
        except Exception as exc:
            last_non_http_exc = exc
            trace_item.update(
                {
                    "status": "exception",
                    "reason": str(exc),
                    "elapsed_ms_from_step": _elapsed_ms(started),
                }
            )
            attempt_trace.append(trace_item)
            _log_exception(
                "llm_step_agent_profile_attempt exception attempt_id=%s style=%s elapsed_ms=%.2f error=%s continue=%s",
                attempt_id,
                style,
                _elapsed_ms(started),
                str(exc),
                idx < len(attempts),
            )
            if idx < len(attempts):
                continue
            raise

    if not response_text:
        if last_http_error is not None:
            return _numeric_fallback_result(
                profile=profile,
                features=features,
                target_center_db=target_center_db,
                prompt_text=prompt_text,
                prompt_feedback=prompt_feedback,
                numeric_step_fn=numeric_step_fn,
                thought=f"LLM HTTP异常（{last_http_error}），回退到数值公式。",
                started=started,
                error_code="llm_http_error",
                attempt_trace=attempt_trace,
            )
        if last_non_http_exc is not None:
            return _numeric_fallback_result(
                profile=profile,
                features=features,
                target_center_db=target_center_db,
                prompt_text=prompt_text,
                prompt_feedback=prompt_feedback,
                numeric_step_fn=numeric_step_fn,
                thought=f"LLM 调用异常（{last_non_http_exc}），回退到数值公式。",
                started=started,
                error_code="llm_exception",
                attempt_trace=attempt_trace,
            )
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            prompt_text=prompt_text,
            prompt_feedback=prompt_feedback,
            numeric_step_fn=numeric_step_fn,
            thought="LLM 未返回有效响应，回退到数值公式。",
            started=started,
            error_code="llm_empty_response",
            attempt_trace=attempt_trace,
        )

    try:
        content = extract_llm_message_content(response_text)
        _log_debug(
            "llm_step_agent_profile_content_extracted style=%s url=%s content_preview=%s",
            used_style,
            used_url,
            str(content).strip().replace("\n", " ")[:240],
        )

        try:
            parsed = parse_llm_json_object(content)
            parse_reason = "json_object"
        except ValueError as parse_exc:
            _log_warning(
                "llm_step_agent_profile_json_parse_failed style=%s reason=%s fallback_parser=plain_text",
                used_style,
                str(parse_exc),
            )
            parsed = parse_llm_profile_from_text(content)
            parse_reason = "plain_text_profile"
            if not isinstance(parsed, dict) or not parsed.get("args"):
                preview = str(content).strip().replace("\n", " ")[:160]
                thought = f"LLM 解析失败（llm_content_not_json_object），回退到数值公式。原始返回预览：{preview}"
                _log_warning(
                    "llm_step_agent_profile_parse_unrecoverable style=%s fallback=numeric error_code=llm_parse_failed content_preview=%s",
                    used_style,
                    preview,
                )
                return _numeric_fallback_result(
                    profile=profile,
                    features=features,
                    target_center_db=target_center_db,
                    prompt_text=prompt_text,
                    prompt_feedback=prompt_feedback,
                    numeric_step_fn=numeric_step_fn,
                    thought=thought,
                    started=started,
                    error_code="llm_parse_failed",
                    attempt_trace=attempt_trace,
                )

        thought = _sanitize_thought_short(
            str(parsed.get("thought") or "LLM 未返回推理过程"), max_len=120
        )
        tool_name = str(parsed.get("tool") or "").strip()
        tool_args = parsed.get("args") if isinstance(parsed.get("args"), dict) else {}

        if not tool_args and isinstance(parsed, dict):
            legacy_keys = (
                "gain_db",
                "compressor_ratio",
                "compressor_threshold_db",
                "eq_low_db",
                "eq_presence_db",
            )
            legacy_args = {key: parsed[key] for key in legacy_keys if key in parsed}
            if legacy_args:
                tool_args = legacy_args

        if not tool_name and tool_args:
            tool_name = "adjust_all"

        _log_debug(
            "llm_step_agent_profile_parsed style=%s parse_reason=%s raw_tool=%s raw_args_keys=%s thought_preview=%s",
            used_style,
            parse_reason,
            tool_name,
            sorted(list(tool_args.keys())) if isinstance(tool_args, dict) else [],
            thought[:120],
        )

        from .tools import sanitize_tool_name, sanitize_tool_args

        resolved_tool_name, tool_valid = sanitize_tool_name(tool_name)
        sanitized_tool_args, has_invalid_arg = sanitize_tool_args(
            resolved_tool_name, tool_args
        )

        _log_info(
            "llm_step_agent_profile_tool_sanitized style=%s raw_tool=%s resolved_tool=%s tool_valid=%s has_invalid_arg=%s sanitized_args=%s",
            used_style,
            tool_name,
            resolved_tool_name,
            tool_valid,
            has_invalid_arg,
            sanitized_tool_args,
        )

        if not tool_valid:
            _log_warning(
                "llm_step_agent_profile_invalid_tool_name style=%s fallback=numeric error_code=llm_invalid_tool_name raw_tool=%s resolved_tool=%s",
                used_style,
                tool_name,
                resolved_tool_name,
            )
            return _numeric_fallback_result(
                profile=profile,
                features=features,
                target_center_db=target_center_db,
                prompt_text=prompt_text,
                prompt_feedback=prompt_feedback,
                numeric_step_fn=numeric_step_fn,
                thought=f"{thought}（工具名无效，已回退数值调参）",
                started=started,
                error_code="llm_invalid_tool_name",
                attempt_trace=attempt_trace,
            )

        if resolved_tool_name == "finish":
            _log_info(
                "llm_step_agent_profile_finish_tool_selected style=%s elapsed_ms=%.2f reason=%s",
                used_style,
                _elapsed_ms(started),
                str(sanitized_tool_args.get("reason", "")),
            )
            return {
                "next_profile": profile,
                "thought": thought,
                "tool_name": "finish",
                "tool_args": sanitized_tool_args,
                "llm_used": True,
                "elapsed_ms": _elapsed_ms(started),
                "parse_reason": parse_reason,
                "api_style": used_style,
                "api_url_used": used_url,
                "attempt_trace": attempt_trace,
            }

        next_profile = execute_tool_fn(resolved_tool_name, sanitized_tool_args, profile)
        out = {
            "next_profile": next_profile,
            "thought": thought,
            "tool_name": resolved_tool_name,
            "tool_args": sanitized_tool_args,
            "llm_used": True,
            "elapsed_ms": _elapsed_ms(started),
            "parse_reason": parse_reason,
            "api_style": used_style,
            "api_url_used": used_url,
            "attempt_trace": attempt_trace,
        }
        if has_invalid_arg:
            out["error_code"] = "llm_invalid_tool_args"
            _log_warning(
                "llm_step_agent_profile_invalid_tool_args_adjusted style=%s error_code=llm_invalid_tool_args resolved_tool=%s sanitized_args=%s",
                used_style,
                resolved_tool_name,
                sanitized_tool_args,
            )

        _log_info(
            "llm_step_agent_profile_success style=%s url=%s elapsed_ms=%.2f resolved_tool=%s llm_used=%s error_code=%s",
            used_style,
            used_url,
            out["elapsed_ms"],
            resolved_tool_name,
            out.get("llm_used"),
            out.get("error_code"),
        )
        return out

    except urllib.error.HTTPError as exc:
        _log_warning(
            "llm_step_agent_profile_http_error style=%s url=%s fallback=numeric error_code=llm_http_error code=%s reason=%s body_preview=%s elapsed_ms=%.2f",
            used_style,
            used_url,
            getattr(exc, "code", None),
            str(exc),
            _http_error_body_preview(exc),
            _elapsed_ms(started),
        )
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            prompt_text=prompt_text,
            prompt_feedback=prompt_feedback,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM HTTP异常（{exc}），回退到数值公式。",
            started=started,
            error_code="llm_http_error",
            attempt_trace=attempt_trace,
        )
    except ValueError as exc:
        _log_warning(
            "llm_step_agent_profile_value_error style=%s url=%s fallback=numeric error_code=llm_parse_failed reason=%s elapsed_ms=%.2f",
            used_style,
            used_url,
            str(exc),
            _elapsed_ms(started),
        )
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            prompt_text=prompt_text,
            prompt_feedback=prompt_feedback,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM 解析失败（{exc}），回退到数值公式。",
            started=started,
            error_code="llm_parse_failed",
            attempt_trace=attempt_trace,
        )
    except Exception as exc:
        _log_exception(
            "llm_step_agent_profile_exception style=%s url=%s fallback=numeric error_code=llm_exception elapsed_ms=%.2f error=%s",
            used_style,
            used_url,
            _elapsed_ms(started),
            str(exc),
        )
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            prompt_text=prompt_text,
            prompt_feedback=prompt_feedback,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM 调用异常（{exc}），回退到数值公式。",
            started=started,
            error_code="llm_exception",
            attempt_trace=attempt_trace,
        )


def _compress_audio_for_ab_judge(
    audio_base64: str,
    source_format: str = "wav",
    target_bitrate: str = "64k",
    max_raw_bytes: int = 1_500_000,
) -> tuple[str, str, str]:
    """压缩音频以减小 API 请求体积（京东云网关限制 4MB body）。

    Returns (compressed_base64, format, mime_type).
    若 ffmpeg 不可用或压缩失败，返回原始数据。
    """
    try:
        raw = base64.b64decode(audio_base64)
    except Exception:
        return audio_base64, source_format, f"audio/{source_format}"

    if len(raw) <= max_raw_bytes:
        return audio_base64, source_format, f"audio/{source_format}"

    try:
        proc = subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                source_format,
                "-i",
                "pipe:0",
                "-ac",
                "1",
                "-ar",
                "16000",
                "-ab",
                target_bitrate,
                "-f",
                "mp3",
                "pipe:1",
            ],
            input=raw,
            capture_output=True,
            timeout=30,
        )
        if proc.returncode == 0 and proc.stdout:
            compressed_b64 = base64.b64encode(proc.stdout).decode("ascii")
            _log_info(
                "ab_judge_audio_compressed original_bytes=%d compressed_bytes=%d ratio=%.1f%%",
                len(raw),
                len(proc.stdout),
                len(proc.stdout) / len(raw) * 100,
            )
            return compressed_b64, "mp3", "audio/mp3"
    except FileNotFoundError:
        _log_warning("ab_judge_compress_ffmpeg_not_found falling_back_to_original")
    except Exception as exc:
        _log_warning("ab_judge_compress_failed error=%s falling_back_to_original", exc)

    return audio_base64, source_format, f"audio/{source_format}"


def llm_ab_judge_audio_pair(
    *,
    prompt: str,
    before_audio_base64: str,
    after_audio_base64: str,
    mime_type: str = "audio/wav",
    before_mime_type: str | None = None,
    after_mime_type: str | None = None,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    maybe_load_env_file()
    # AB Judge 模型优先级：
    # 1) AB_JUDGE_MODEL（显式配置）
    # 2) Gemini 3-Pro-Preview（AB 听感评测默认模型）
    # 3) LLM_MODEL（与主链路一致，保证可用）
    # 4) gpt-4o-mini（兜底）
    primary_model = str(os.environ.get("AB_JUDGE_MODEL") or "").strip()
    fallback_model = str(os.environ.get("LLM_MODEL") or "").strip()
    model_candidates = [
        primary_model,
        "Gemini 3-Pro-Preview",
        fallback_model,
        "gpt-4o-mini",
    ]
    dedup_models: list[str] = []
    for model in model_candidates:
        m = str(model or "").strip()
        if not m or m in dedup_models:
            continue
        dedup_models.append(m)
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("AB_JUDGE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    # 优先取专用变量，回退到 LLM_API_URL（与 Agent 链路共用 base URL），
    # 再回退到 OpenAI 默认。不再硬编码具体端点路径，由 _build_llm_attempt_plan
    # 自动派生 /chat/completions → /messages → /responses 三条路径，
    # 确保与 Agent LLM 步骤使用同样的多 URL 尝试逻辑，避免格式错误导致 400。
    api_url = (
        os.environ.get("AB_JUDGE_API_URL")
        or os.environ.get("LLM_API_URL")
        or "https://api.openai.com/v1/chat/completions"
    ).strip()
    response_api_url = (
        os.environ.get("AB_JUDGE_RESPONSE_API_URL")
        or os.environ.get("LLM_API_Response")
        or ""
    ).strip()
    timeout = int(os.environ.get("AB_JUDGE_TIMEOUT", "120"))

    if not api_key:
        raise RuntimeError("ab_judge_missing_api_key")

    def _normalize_audio_mime(value: str | None) -> str:
        candidate = str(value or "").strip().lower()
        if candidate:
            return candidate
        fallback = str(mime_type or "audio/wav").strip().lower()
        return fallback or "audio/wav"

    def _mime_to_audio_format(value: str) -> str:
        mime_value = str(value or "audio/wav").strip().lower()
        if "wav" in mime_value:
            return "wav"
        if "mp3" in mime_value or "mpeg" in mime_value:
            return "mp3"
        if "flac" in mime_value:
            return "flac"
        if "mp4" in mime_value or "m4a" in mime_value or "aac" in mime_value:
            return "mp4"
        return "wav"

    before_audio_mime = _normalize_audio_mime(before_mime_type)
    after_audio_mime = _normalize_audio_mime(after_mime_type)
    before_original_format = _mime_to_audio_format(before_audio_mime)
    after_original_format = _mime_to_audio_format(after_audio_mime)

    # 压缩音频：WAV→MP3 以减小请求体积（京东云网关限制 4MB body）
    before_audio_base64, _, before_audio_mime = _compress_audio_for_ab_judge(
        before_audio_base64,
        before_original_format,
    )
    after_audio_base64, _, after_audio_mime = _compress_audio_for_ab_judge(
        after_audio_base64,
        after_original_format,
    )

    system_msg = (
        "你是专业音频盲测评审。"
        "注意：输入中的 sample_a/sample_b 仅是样本标识，不代表是否被修改或优化。"
        "严禁根据名称、顺序或先验假设判断优劣，只能基于音频内容本身比较。"
        "只返回 JSON。"
    )
    user_msg = (
        f"目标: {prompt}\n"
        "盲测规则: sample_a 与 sample_b 都可能是原始或修改版本，禁止基于名称推断。\n"
        "你将收到两段真实音频输入：sample_a 与 sample_b。\n"
        '返回 JSON: {"winner":"sample_a|sample_b|tie","confidence":0~1,'
        '"reason":"...","scores":{"sample_a":0~1,"sample_b":0~1}}'
    )
    req_id, trc_id = _current_trace_ids()
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    if trc_id and trc_id != "-":
        headers["Trace-Id"] = trc_id
    if req_id and req_id != "-":
        headers["X-Request-Id"] = req_id
    attempts = _build_llm_attempt_plan(api_url, response_api_url)
    started = time.perf_counter()
    response_text = ""
    used_model = dedup_models[0] if dedup_models else "gpt-4o-mini"
    used_url = api_url
    last_exc: Exception | None = None
    evaluation_mode = "audio_input"
    evaluation_note = "基于两段真实音频做盲测对比。"
    audio_input_error = ""
    text_fallback_error = ""
    audio_format_rejected = (
        False  # True 一旦遇到 400/422（网关不支持 input_audio 格式）
    )

    # 构建音频内容块：根据模型类型选择不同格式
    # Gemini 模型（京东云代理）使用 Google 原生 contents/parts/inlineData 格式
    # 非 Gemini 模型使用 OpenAI 兼容 messages + image_url data URI 格式
    def _is_gemini_model(name: str) -> bool:
        low = str(name or "").lower()
        return "gemini" in low

    def _build_gemini_body(model_name: str) -> dict[str, Any]:
        """构建 Google 原生 Gemini 请求体（京东云代理格式）。"""
        return {
            "model": model_name,
            "contents": {
                "role": "user",
                "parts": [
                    {"text": system_msg + "\n\n" + user_msg},
                    {"text": "以下是 sample_a 的音频："},
                    {
                        "inlineData": {
                            "mimeType": before_audio_mime,
                            "data": str(before_audio_base64 or ""),
                        }
                    },
                    {"text": "以下是 sample_b 的音频："},
                    {
                        "inlineData": {
                            "mimeType": after_audio_mime,
                            "data": str(after_audio_base64 or ""),
                        }
                    },
                ],
            },
        }

    _openai_audio_content_items = [
        {"type": "text", "text": user_msg},
        {"type": "text", "text": "以下是 sample_a 的音频："},
        {
            "type": "image_url",
            "image_url": {
                "url": f"data:{before_audio_mime};base64,{before_audio_base64}",
            },
        },
        {"type": "text", "text": "以下是 sample_b 的音频："},
        {
            "type": "image_url",
            "image_url": {
                "url": f"data:{after_audio_mime};base64,{after_audio_base64}",
            },
        },
    ]

    def _build_openai_body(model_name: str, style: str) -> dict[str, Any]:
        """构建 OpenAI 兼容请求体。"""
        if style == "responses":
            return {
                "model": model_name,
                "input": [
                    {
                        "role": "system",
                        "content": [{"type": "text", "text": system_msg}],
                    },
                    {
                        "role": "user",
                        "content": _openai_audio_content_items,
                    },
                ],
                "temperature": 0.2,
                "max_output_tokens": 10240,
            }
        return {
            "model": model_name,
            "messages": [
                {"role": "system", "content": system_msg},
                {
                    "role": "user",
                    "content": _openai_audio_content_items,
                },
            ],
            "temperature": 0.2,
            "max_tokens": 10240,
        }

    for model_idx, model_name in enumerate(dedup_models, start=1):
        switch_to_next_model = False

        # Gemini 模型只需尝试 /responses 端点（Google 原生格式）
        if _is_gemini_model(model_name):
            gemini_url = None
            for _style, _url in attempts:
                if _url.rstrip("/").endswith("/responses"):
                    gemini_url = _url
                    break
            if not gemini_url:
                # 没有 /responses 端点，跳过此模型
                continue

            body = _build_gemini_body(model_name)
            try:
                response_text = _post_json_with_retry(
                    api_url=gemini_url,
                    body=body,
                    headers=headers,
                    timeout=timeout,
                    max_retries=3,
                    backoff_base=0.8,
                    max_backoff=10.0,
                )
                used_model = model_name
                used_url = gemini_url
                last_exc = None
                break
            except urllib.error.HTTPError as exc:
                body_preview = _http_error_body_preview(exc)
                last_exc = exc
                _log_warning(
                    "llm_ab_judge_gemini_http_error model=%s url=%s code=%s body=%s",
                    model_name,
                    gemini_url,
                    getattr(exc, "code", None),
                    body_preview,
                )
                error_code_http = getattr(exc, "code", None)
                if error_code_http in (400, 422):
                    audio_format_rejected = True
                    if not audio_input_error:
                        detail = str(body_preview or str(exc)).strip()
                        detail = re.sub(r"\s+", " ", detail)
                        audio_input_error = (
                            f"HTTP {error_code_http}: {detail[:240]}"
                        ).strip()
                continue
            except Exception as exc:
                last_exc = exc
                _log_warning(
                    "llm_ab_judge_gemini_exception model=%s url=%s error=%s",
                    model_name,
                    gemini_url,
                    str(exc),
                )
                continue

        # 非 Gemini 模型使用 OpenAI 兼容格式
        for idx, (style, url) in enumerate(attempts, start=1):
            body = _build_openai_body(model_name, style)

            try:
                response_text = _post_json_with_retry(
                    api_url=url,
                    body=body,
                    headers=headers,
                    timeout=timeout,
                    max_retries=3,
                    backoff_base=0.8,
                    max_backoff=10.0,
                )
                used_model = model_name
                used_url = url
                last_exc = None
                break
            except urllib.error.HTTPError as exc:
                body_preview = _http_error_body_preview(exc)
                last_exc = exc
                _log_warning(
                    "llm_ab_judge_attempt_http_error model=%s model_attempt=%s/%s attempt=%s/%s url=%s code=%s body=%s",
                    model_name,
                    model_idx,
                    len(dedup_models),
                    idx,
                    len(attempts),
                    url,
                    getattr(exc, "code", None),
                    body_preview,
                )

                # 模型不存在：直接切换到下一个候选模型，避免在同模型下重复失败。
                low_body = str(body_preview or "").lower()
                error_code_http = getattr(exc, "code", None)
                if (
                    error_code_http == 404
                    and "model" in low_body
                    and "not found" in low_body
                ):
                    switch_to_next_model = True
                    break

                # 400/422：网关不支持 input_audio 格式，直接放弃当前模型的所有端点，
                # 标记 audio_format_rejected 以便后续降级到纯文本重试。
                if error_code_http in (400, 422):
                    audio_format_rejected = True
                    if not audio_input_error:
                        detail = str(body_preview or str(exc)).strip()
                        detail = re.sub(r"\s+", " ", detail)
                        audio_input_error = (
                            f"HTTP {error_code_http}: {detail[:240]}"
                        ).strip()
                    _log_warning(
                        "llm_ab_judge_audio_format_rejected model=%s url=%s code=%s switching_to_text_only",
                        model_name,
                        url,
                        error_code_http,
                    )
                    switch_to_next_model = True
                    break

                if idx < len(attempts):
                    continue
                # 当前模型所有端点都失败，尝试下一个模型
                switch_to_next_model = True
                break
            except Exception as exc:
                last_exc = exc
                _log_warning(
                    "llm_ab_judge_attempt_exception model=%s model_attempt=%s/%s attempt=%s/%s url=%s error=%s",
                    model_name,
                    model_idx,
                    len(dedup_models),
                    idx,
                    len(attempts),
                    url,
                    str(exc),
                )
                if idx < len(attempts):
                    continue
                switch_to_next_model = True
                break

        if response_text:
            break
        if switch_to_next_model:
            continue

    # 若所有 input_audio 尝试均被拒（400/422），降级为纯文本模式重试各模型。
    # 此时模型无法听到真实音频，但至少能基于文字目标描述给出评估结论，
    # 优于直接抛出 ab_judge_failed 让整个 AB 评判无结果。
    if not response_text and audio_format_rejected:
        _log_warning(
            "llm_ab_judge_all_audio_attempts_rejected falling_back_to_text_only models=%s",
            dedup_models,
        )
        text_url = attempts[0][1] if attempts else api_url  # 优先用 /chat/completions
        text_user_msg = (
            f"目标: {prompt}\n"
            "注意：当前接口不支持音频输入，无法传入真实音频。\n"
            "请基于目标描述，对'样本调优前后'进行推测性评估（通常调优后偏好更高）。\n"
            '返回 JSON: {"winner":"sample_a|sample_b|tie","confidence":0~1,'
            '"reason":"...","scores":{"sample_a":0~1,"sample_b":0~1}}'
        )
        for text_model in dedup_models:
            try:
                text_body: dict[str, Any] = {
                    "model": text_model,
                    "messages": [
                        {"role": "system", "content": system_msg},
                        {"role": "user", "content": text_user_msg},
                    ],
                    "temperature": 0.2,
                    "max_tokens": 10240,
                }
                response_text = _post_json_with_retry(
                    api_url=text_url,
                    body=text_body,
                    headers=headers,
                    timeout=timeout,
                    max_retries=2,
                    backoff_base=0.8,
                    max_backoff=5.0,
                )
                used_model = text_model
                used_url = text_url
                last_exc = None
                evaluation_mode = "text_only_fallback"
                evaluation_note = (
                    "音频输入被网关拒绝，已降级为纯文本推测评测，"
                    "模型未实际听取两段音频。"
                )
                _log_warning(
                    "llm_ab_judge_text_only_fallback_success model=%s url=%s",
                    text_model,
                    text_url,
                )
                break
            except urllib.error.HTTPError as text_exc:
                text_preview = _http_error_body_preview(text_exc)
                text_fallback_error = (
                    f"HTTP {getattr(text_exc, 'code', None)}: "
                    f"{str(text_preview or text_exc).strip()}"
                )[:280]
                _log_warning(
                    "llm_ab_judge_text_only_fallback_failed model=%s error=%s",
                    text_model,
                    text_fallback_error,
                )
                last_exc = text_exc
            except Exception as text_exc:
                text_fallback_error = str(text_exc)[:280]
                _log_warning(
                    "llm_ab_judge_text_only_fallback_failed model=%s error=%s",
                    text_model,
                    text_fallback_error,
                )
                last_exc = text_exc

    if not response_text and last_exc is not None:
        if audio_format_rejected:
            fail_parts = [
                "ab_judge_failed:text_only_fallback_failed",
                "evaluation_mode=text_only_fallback",
                (
                    "evaluation_note=音频输入被网关拒绝，"
                    "已尝试纯文本兜底，但纯文本评测也失败"
                ),
            ]
            if audio_input_error:
                fail_parts.append(f"audio_input_error={audio_input_error}")
            if text_fallback_error:
                fail_parts.append(f"text_fallback_error={text_fallback_error}")
            raise RuntimeError(" | ".join(fail_parts))
        raise last_exc

    content = extract_llm_message_content(response_text)

    def _parse_ab_judge_text_fallback(text: str) -> dict[str, Any] | None:
        s = str(text or "").strip()
        if not s:
            return None
        s_low = s.lower()
        signal_found = False

        winner = "tie"
        if any(
            key in s_low
            for key in [
                "sample_b",
                "after",
                "b better",
                "winner: b",
                "调优后",
                "后者更好",
                "样本b",
                "样本 b",
            ]
        ):
            winner = "after"
            signal_found = True
        elif any(
            key in s_low
            for key in [
                "sample_a",
                "before",
                "a better",
                "winner: a",
                "调优前",
                "前者更好",
                "样本a",
                "样本 a",
            ]
        ):
            winner = "before"
            signal_found = True
        elif any(key in s_low for key in ["tie", "相当", "接近", "难分伯仲"]):
            winner = "tie"
            signal_found = True

        confidence = 0.0
        conf_match = re.search(
            r"confidence[^0-9]*([0-9]+(?:\.[0-9]+)?)\s*%?", s, flags=re.IGNORECASE
        )
        if conf_match:
            try:
                conf_val = float(conf_match.group(1))
                confidence = conf_val / 100.0 if conf_val > 1.0 else conf_val
                signal_found = True
            except Exception:
                confidence = 0.0

        score_before = 0.0
        score_after = 0.0
        before_match = re.search(
            r"(?:sample_a|before|样本\s*a|\ba\b)[^0-9-]*(-?[0-9]+(?:\.[0-9]+)?)",
            s,
            flags=re.IGNORECASE,
        )
        after_match = re.search(
            r"(?:sample_b|after|样本\s*b|\bb\b)[^0-9-]*(-?[0-9]+(?:\.[0-9]+)?)",
            s,
            flags=re.IGNORECASE,
        )
        if before_match:
            try:
                score_before = float(before_match.group(1))
                signal_found = True
            except Exception:
                score_before = 0.0
        if after_match:
            try:
                score_after = float(after_match.group(1))
                signal_found = True
            except Exception:
                score_after = 0.0

        if not signal_found:
            return None

        reason = re.sub(r"\s+", " ", s).strip()
        if len(reason) > 180:
            reason = reason[:179] + "…"

        return {
            "winner": winner,
            "confidence": confidence,
            "reason": reason,
            "scores": {"before": score_before, "after": score_after},
        }

    try:
        parsed = parse_llm_json_object(content)
    except ValueError:
        parsed = _parse_ab_judge_text_fallback(content)
        if not isinstance(parsed, dict):
            raise RuntimeError("ab_judge_parse_failed:bad json")
        _log_warning(
            "llm_ab_judge_text_fallback_used model=%s url=%s content_preview=%s",
            used_model,
            used_url,
            str(content).strip().replace("\n", " ")[:240],
        )

    winner_raw = str(parsed.get("winner") or "").strip().lower()
    if winner_raw in {"sample_a", "a", "before", "first", "left"}:
        winner = "before"
    elif winner_raw in {"sample_b", "b", "after", "second", "right"}:
        winner = "after"
    elif winner_raw in {"tie", "draw", "equal", "same", "平局", "相当"}:
        winner = "tie"
    else:
        winner = "tie"

    confidence_raw = parsed.get("confidence", 0.0)
    try:
        confidence = float(confidence_raw)
    except Exception:
        confidence = 0.0
    if confidence < 0.0:
        confidence = 0.0
    if confidence > 1.0:
        confidence = 1.0

    reason = str(parsed.get("reason") or "").strip()
    scores_obj = parsed.get("scores") if isinstance(parsed.get("scores"), dict) else {}

    def _pick_score_value(d: dict[str, Any], keys: tuple[str, ...]) -> Any:
        for key in keys:
            if key in d:
                return d.get(key)
        return 0.0

    try:
        score_before = float(
            _pick_score_value(scores_obj, ("sample_a", "before", "a", "left"))
        )
    except Exception:
        score_before = 0.0
    try:
        score_after = float(
            _pick_score_value(scores_obj, ("sample_b", "after", "b", "right"))
        )
    except Exception:
        score_after = 0.0

    # 若模型返回“空判定”（winner/scores/reason 全缺失或无效），
    # 不应被视作成功结果，否则前端会显示“平局 0 分、说明无”。
    if (
        winner == "tie"
        and confidence == 0.0
        and not reason
        and score_before == 0.0
        and score_after == 0.0
    ):
        content_preview = re.sub(r"\s+", " ", str(content or "")).strip()
        if content_preview:
            if len(content_preview) > 180:
                content_preview = content_preview[:179] + "…"
            reason = f"模型返回非结构化结论：{content_preview}"
        else:
            raise RuntimeError("ab_judge_parse_failed:empty_judge_fields")

    return {
        "winner": winner,
        "confidence": confidence,
        "reason": reason,
        "scores": {"before": score_before, "after": score_after},
        "elapsed_ms": _elapsed_ms(started),
        "model": used_model,
        "api_url": used_url,
        "evaluation_mode": evaluation_mode,
        "evaluation_note": evaluation_note,
        "audio_input_error": audio_input_error,
    }
