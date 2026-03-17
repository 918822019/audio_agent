from __future__ import annotations

from typing import Any, Callable
import json
import os
import random
import re
import socket
import time
import urllib.error
import urllib.request
import logging

from audio_agent.api import events as api_events
from audio_agent.api.services.error_utils import normalize_error_code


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

    choices = raw.get("choices")
    if isinstance(choices, list) and choices:
        first = choices[0] if isinstance(choices[0], dict) else {}
        message = first.get("message") if isinstance(first, dict) else None
        if isinstance(message, dict):
            content = message.get("content")
            if isinstance(content, str) and content.strip():
                return content
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict):
                        txt = part.get("text")
                        if isinstance(txt, str) and txt.strip():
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
            if isinstance(content, list):
                for part in content:
                    if isinstance(part, dict):
                        txt = part.get("text")
                        if isinstance(txt, str) and txt.strip():
                            return txt
            elif isinstance(content, str) and content.strip():
                return content

    output_text = raw.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text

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


def _numeric_fallback_result(
    *,
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    numeric_step_fn,
    thought: str,
    started: float,
    error_code: str,
) -> dict[str, Any]:
    fallback = numeric_step_fn(profile, features, target_center_db)
    return {
        "next_profile": fallback,
        "thought": thought,
        "tool_name": "numeric",
        "tool_args": {},
        "llm_used": False,
        "elapsed_ms": _elapsed_ms(started),
        "error_code": str(error_code),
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
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, socket.timeout):
            if attempt < max_retries:
                wait = min(
                    backoff_base * (2 ** (attempt - 1)), max_backoff
                ) + random.uniform(0, 0.5)
                time.sleep(wait)
                continue
            raise


def llm_parse_prompt(
    prompt: str,
    style_target_center_db: dict[str, float] | None = None,
    style_fallback_fn: Callable[[str], dict[str, Any]] | None = None,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    style_target_center_db = style_target_center_db or {}
    fallback_fn = style_fallback_fn or (lambda _p: {"style_id": "natural_chat", "confidence": 0.0, "reason": "keyword_fallback", "matched": [], "scores": {}, "llm_trace": []})

    model_name = os.environ.get("LLM_MODEL", "Gemini-2.5-pro")
    api_key = str(api_key_override or "").strip()
    api_url = os.environ.get("LLM_API_URL", "https://api.openai.com/v1/chat/completions")

    if not api_key or not str(prompt or "").strip():
        out = dict(fallback_fn(prompt))
        out["reason"] = "missing_api_key_or_empty_prompt"
        out["llm_trace"] = [{"attempted": False, "source": "keyword_fallback", "reason": "missing_api_key_or_empty_prompt", "elapsed_ms": 0.0, "model": model_name, "api_url": api_url}]
        return out

    system_msg = (
        "Map prompt to one style_id from: natural_chat, clear_bright, warm_close, radio_host. "
        "Return JSON only: {\"style_id\":\"...\",\"confidence\":0~1,\"reason\":\"...\",\"matched\":[],\"scores\":{}}"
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
        style_id = str(parsed.get("style_id") or parsed.get("parsed_style_id") or "natural_chat")
        if style_target_center_db and style_id not in style_target_center_db:
            style_id = "natural_chat"
        return {
            "style_id": style_id,
            "confidence": float(parsed.get("confidence") or 0.0),
            "reason": str(parsed.get("reason") or "llm_parsed"),
            "matched": parsed.get("matched") if isinstance(parsed.get("matched"), list) else [],
            "scores": parsed.get("scores") if isinstance(parsed.get("scores"), dict) else {},
            "llm_trace": [{"attempted": True, "source": "llm", "reason": "llm_success", "elapsed_ms": _elapsed_ms(started), "model": model_name, "api_url": api_url}],
        }
    except urllib.error.HTTPError as exc:
        out = dict(fallback_fn(prompt))
        out["reason"] = "llm_http_error_fallback"
        out["llm_trace"] = [{"attempted": True, "source": "keyword_fallback", "reason": "llm_http_error", "elapsed_ms": _elapsed_ms(started), "model": model_name, "api_url": api_url, "error": str(exc)}]
        return out
    except Exception as exc:
        out = dict(fallback_fn(prompt))
        out["reason"] = "llm_exception_fallback"
        out["llm_trace"] = [{"attempted": True, "source": "keyword_fallback", "reason": "llm_exception", "elapsed_ms": _elapsed_ms(started), "model": model_name, "api_url": api_url, "error": str(exc)}]
        return out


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
    api_key_override: str | None = None,
    api_key: str | None = None,
    request_api_key: str | None = None,
    llm_api_key: str | None = None,
) -> dict[str, Any]:
    maybe_load_env_file()
    model_name = os.environ.get("LLM_MODEL", "Gemini-2.5-pro")
    api_key_resolved = (
        str(api_key_override or "").strip()
        or str(api_key or "").strip()
        or str(request_api_key or "").strip()
        or str(llm_api_key or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )
    timeout = int(os.environ.get("LLM_TIMEOUT", "120"))
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.2"))
    max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "10240"))

    if not api_key_resolved:
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            numeric_step_fn=numeric_step_fn,
            thought="无 API Key，使用数值公式调参。",
            started=time.perf_counter(),
            error_code="llm_missing_api_key",
        )

    tools_desc = "\n".join(
        (
            f'- {name}: {info.get("description", "")}  参数: '
            f'{json.dumps(info.get("params", {}), ensure_ascii=False)}'
        )
        for name, info in (agent_tools or {}).items()
    )

    user_content = (
        f"目标风格: {style_id}\n"
        f"目标响度: {target_center_db} dBFS\n"
        f"当前音频特征: {json.dumps(features, ensure_ascii=False)}\n"
        f"当前 profile: {json.dumps(profile, ensure_ascii=False)}\n"
        f"历史记录: {json.dumps(history[-3:] if len(history) > 3 else history, ensure_ascii=False)}\n"
        f"可用工具:\n{tools_desc}\n"
        '输出 JSON: {"thought":"...","tool":"...","args":{...}}'
    )

    body = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": "你是专业音频调音师，只输出 JSON。"},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key_resolved}"}
    started = time.perf_counter()

    try:
        response_text = _post_json_with_retry(
            api_url=api_url,
            body=body,
            headers=headers,
            timeout=timeout,
            max_retries=int(os.environ.get("LLM_MAX_RETRIES", "3")),
            backoff_base=float(os.environ.get("LLM_RETRY_BACKOFF_BASE", "0.8")),
            max_backoff=float(os.environ.get("LLM_RETRY_MAX_BACKOFF", "10.0")),
        )
        content = extract_llm_message_content(response_text)
        try:
            parsed = parse_llm_json_object(content)
        except ValueError:
            parsed = parse_llm_profile_from_text(content)
            if not isinstance(parsed, dict) or not parsed.get("args"):
                preview = str(content).strip().replace("\n", " ")[:80]
                thought = f"LLM 解析失败（llm_content_not_json_object），回退到数值公式。原始返回预览：{preview}"
                return _numeric_fallback_result(
                    profile=profile,
                    features=features,
                    target_center_db=target_center_db,
                    numeric_step_fn=numeric_step_fn,
                    thought=thought,
                    started=started,
                    error_code="llm_parse_failed",
                )
        thought = _sanitize_thought_short(str(parsed.get("thought") or "LLM 未返回推理过程"), max_len=120)
        tool_name = str(parsed.get("tool") or "").strip()
        tool_args = parsed.get("args") if isinstance(parsed.get("args"), dict) else {}

        if not tool_name and parsed.get("args"):
            tool_name = "adjust_all"

        from .tools import sanitize_tool_name, sanitize_tool_args

        resolved_tool_name, tool_valid = sanitize_tool_name(tool_name)
        sanitized_tool_args, has_invalid_arg = sanitize_tool_args(resolved_tool_name, tool_args)

        if not tool_valid:
            return _numeric_fallback_result(
                profile=profile,
                features=features,
                target_center_db=target_center_db,
                numeric_step_fn=numeric_step_fn,
                thought=f"{thought}（工具名无效，已回退数值调参）",
                started=started,
                error_code="llm_invalid_tool_name",
            )

        if resolved_tool_name == "finish":
            return {
                "next_profile": profile,
                "thought": thought,
                "tool_name": "finish",
                "tool_args": sanitized_tool_args,
                "llm_used": True,
                "elapsed_ms": _elapsed_ms(started),
                "parse_reason": "json",
            }

        next_profile = execute_tool_fn(resolved_tool_name, sanitized_tool_args, profile)
        out = {
            "next_profile": next_profile,
            "thought": thought,
            "tool_name": resolved_tool_name,
            "tool_args": sanitized_tool_args,
            "llm_used": True,
            "elapsed_ms": _elapsed_ms(started),
            "parse_reason": "json",
        }
        if has_invalid_arg:
            out["error_code"] = "llm_invalid_tool_args"
        return out

    except urllib.error.HTTPError as exc:
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM HTTP异常（{exc}），回退到数值公式。",
            started=started,
            error_code="llm_http_error",
        )
    except ValueError as exc:
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM 解析失败（{exc}），回退到数值公式。",
            started=started,
            error_code="llm_parse_failed",
        )
    except Exception as exc:
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM 调用异常（{exc}），回退到数值公式。",
            started=started,
            error_code="llm_exception",
        )


def llm_ab_judge_audio_pair(
    *,
    prompt: str,
    before_audio_base64: str,
    after_audio_base64: str,
    mime_type: str = "audio/wav",
    api_key_override: str | None = None,
) -> dict[str, Any]:
    maybe_load_env_file()
    model_name = os.environ.get("AB_JUDGE_MODEL") or os.environ.get("LLM_MODEL") or "Gemini-2.5-pro"
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("AB_JUDGE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get("AB_JUDGE_API_URL", "https://modelservice.jdcloud.com/v1/messages")
    timeout = int(os.environ.get("AB_JUDGE_TIMEOUT", "120"))

    if not api_key:
        raise RuntimeError("ab_judge_missing_api_key")

    payload = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": "你是专业音频评测专家，只返回 JSON。"},
            {"role": "user", "content": f"目标: {prompt}"},
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    req = urllib.request.Request(
        api_url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            response_text = resp.read().decode("utf-8", errors="replace")
        content = extract_llm_message_content(response_text)
        parsed = parse_llm_json_object(content)
    except ValueError as exc:
        raise RuntimeError(f"ab_judge_parse_failed:{exc}")
    return {
        "winner": str(parsed.get("winner") or "tie"),
        "confidence": float(parsed.get("confidence") or 0.0),
        "reason": str(parsed.get("reason") or ""),
        "scores": parsed.get("scores") if isinstance(parsed.get("scores"), dict) else {"before": 0.0, "after": 0.0},
        "elapsed_ms": 0.0,
        "model": model_name,
        "api_url": api_url,
    }
