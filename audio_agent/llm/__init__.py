# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/llm/__init__.py
from __future__ import annotations

"""Canonical generic LLM HTTP/OpenAI-compatible helpers."""

import json
import random
import socket
import time
import urllib.error
import urllib.request
from typing import Any, Callable


JsonDict = dict[str, Any]
RetryHook = Callable[..., None]


def infer_api_style_from_url(url: str) -> str:
    """执行 `infer_api_style_from_url` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        url (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    normalized = str(url or "").lower()
    if "/chat/completions" in normalized:
        return "chat_completions"
    if "/responses" in normalized or "/v1/messages" in normalized:
        return "responses"
    return "chat_completions"


def build_prompt_parse_payload(
    *, style: str, model_name: str, system_msg: str, user_msg: str
) -> JsonDict:
    """构建prompt parse payload。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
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
                    "content": [{"type": "text", "text": user_msg}],
                },
            ],
            "temperature": 0.2,
            "max_output_tokens": 10240,
        }
    return {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }


def _as_json_dict(value: Any) -> JsonDict | None:
    """执行 `_as_json_dict` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, dict):
        return value
    return None


def _as_json_list(value: Any) -> list[Any] | None:
    """执行 `_as_json_list` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, list):
        return value
    return None


def _extract_text_from_any(value: Any) -> str | None:
    """执行 `_extract_text_from_any` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    if isinstance(value, list):
        for item in value:
            text = _extract_text_from_any(item)
            if text:
                return text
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
            if key not in value:
                continue
            text = _extract_text_from_any(value.get(key))
            if text:
                return text
        return None
    return None


def extract_llm_message_content(response_text: str) -> str:
    """提取llm message content。自动生成注释，请校验并补充。
    
    Args:
        response_text (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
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
            extracted = _extract_text_from_any(content)
            if extracted:
                return extracted
        maybe_text = first.get("text") if isinstance(first, dict) else None
        if isinstance(maybe_text, str) and maybe_text.strip():
            return maybe_text

    output = raw.get("output")
    if isinstance(output, list) and output:
        for item in output:
            if not isinstance(item, dict):
                continue
            extracted = _extract_text_from_any(item.get("content"))
            if extracted:
                return extracted

    output_text = raw.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    candidates = raw.get("candidates")
    if isinstance(candidates, list) and candidates:
        first_candidate = candidates[0] if isinstance(candidates[0], dict) else {}
        candidate_content = first_candidate.get("content")
        if isinstance(candidate_content, dict):
            extracted = _extract_text_from_any(candidate_content.get("parts"))
            if extracted:
                return extracted

    return json.dumps(raw, ensure_ascii=False)


def _extract_json_dict_from_text(text: str) -> JsonDict | None:
    """执行 `_extract_json_dict_from_text` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        text (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    stripped = str(text or "").strip()
    if not stripped:
        return None
    try:
        data = json.loads(stripped)
    except Exception:
        return None
    return _as_json_dict(data)


def _extract_text_from_messages_response(data: JsonDict) -> str | None:
    """执行 `_extract_text_from_messages_response` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        data (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    output = _as_json_list(data.get("output"))
    if not output:
        return None
    for item in output:
        item_dict = _as_json_dict(item)
        if item_dict is None:
            continue
        content = item_dict.get("content")
        if isinstance(content, str) and content.strip():
            return content.strip()
        content_list = _as_json_list(content)
        if not content_list:
            continue
        for part in content_list:
            part_dict = _as_json_dict(part)
            if part_dict is None:
                continue
            text = part_dict.get("text")
            if isinstance(text, str) and text.strip():
                return text.strip()
    return None


def parse_openai_style_response(raw: str) -> JsonDict | None:
    """解析openai style response。自动生成注释，请校验并补充。
    
    Args:
        raw (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    data = _extract_json_dict_from_text(raw)
    if data is None:
        return None

    choices = _as_json_list(data.get("choices"))
    if choices:
        first = _as_json_dict(choices[0])
        if first is not None:
            message = _as_json_dict(first.get("message"))
            if message is not None:
                content = message.get("content")
                if isinstance(content, str) and content.strip():
                    inner = _extract_json_dict_from_text(content)
                    if inner is not None:
                        return inner
                if isinstance(content, dict):
                    text = content.get("text")
                    if isinstance(text, str) and text.strip():
                        inner = _extract_json_dict_from_text(text)
                        if inner is not None:
                            return inner

    message_text = _extract_text_from_messages_response(data)
    if isinstance(message_text, str) and message_text.strip():
        inner = _extract_json_dict_from_text(message_text)
        if inner is not None:
            return inner

    output_text = data.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        inner = _extract_json_dict_from_text(output_text)
        if inner is not None:
            return inner

    return None


def http_error_body_preview(exc: urllib.error.HTTPError, limit: int = 1200) -> str:
    """执行 `http_error_body_preview` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        exc (Any): 参数说明。
        limit (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        raw = exc.read().decode("utf-8", errors="replace")
    except Exception:
        return ""
    text = " ".join(str(raw).split())
    if len(text) > limit:
        return text[: limit - 1] + "…"
    return text


def post_json(
    *,
    api_url: str,
    body: JsonDict,
    headers: dict[str, str],
    timeout: int,
) -> str:
    """执行 `post_json` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    req = urllib.request.Request(
        api_url,
        data=json.dumps(body).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read().decode("utf-8", errors="replace")


def post_json_with_retry(
    *,
    api_url: str,
    body: JsonDict,
    headers: dict[str, str],
    timeout: int,
    max_retries: int,
    backoff_base: float,
    max_backoff: float,
    retry_jitter_max: float = 0.5,
    on_retry_429: RetryHook | None = None,
    on_retry_network_error: RetryHook | None = None,
) -> str:
    """执行 `post_json_with_retry` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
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
                ) + random.uniform(0, retry_jitter_max)
                if on_retry_429 is not None:
                    on_retry_429(
                        attempt=attempt,
                        max_retries=max_retries,
                        wait_s=wait,
                        error=exc,
                    )
                time.sleep(wait)
                continue
            raise
        except (urllib.error.URLError, socket.timeout) as exc:
            if attempt < max_retries:
                wait = min(
                    backoff_base * (2 ** (attempt - 1)), max_backoff
                ) + random.uniform(0, retry_jitter_max)
                if on_retry_network_error is not None:
                    on_retry_network_error(
                        attempt=attempt,
                        max_retries=max_retries,
                        wait_s=wait,
                        error=exc,
                    )
                time.sleep(wait)
                continue
            raise


__all__ = [
    "JsonDict",
    "infer_api_style_from_url",
    "build_prompt_parse_payload",
    "extract_llm_message_content",
    "parse_openai_style_response",
    "http_error_body_preview",
    "post_json",
    "post_json_with_retry",
]
