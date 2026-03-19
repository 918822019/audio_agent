from __future__ import annotations

import json
from typing import Any


JsonDict = dict[str, Any]


def infer_api_style_from_url(url: str) -> str:
    u = str(url or "").lower()
    if "/chat/completions" in u:
        return "chat_completions"
    if "/responses" in u or "/v1/messages" in u:
        return "responses"
    return "chat_completions"


def build_prompt_parse_payload(
    *, style: str, model_name: str, system_msg: str, user_msg: str
) -> JsonDict:
    if style == "responses":
        return {
            "model": model_name,
            "input": [
                {"role": "system", "content": [{"type": "text", "text": system_msg}]},
                {"role": "user", "content": [{"type": "text", "text": user_msg}]},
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
    if isinstance(value, dict):
        return value
    return None


def _as_json_list(value: Any) -> list[Any] | None:
    if isinstance(value, list):
        return value
    return None


def _extract_text_from_messages_response(data: JsonDict) -> str | None:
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
        if content_list:
            for part in content_list:
                part_dict = _as_json_dict(part)
                if part_dict is None:
                    continue
                txt = part_dict.get("text")
                if isinstance(txt, str) and txt.strip():
                    return txt.strip()
    return None


def parse_openai_style_response(raw: str) -> JsonDict | None:
    try:
        data = _as_json_dict(json.loads(raw))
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
                        inner = _as_json_dict(json.loads(content))
                        if inner is not None:
                            return inner
                    if isinstance(content, dict):
                        txt = content.get("text")
                        if isinstance(txt, str) and txt.strip():
                            inner = _as_json_dict(json.loads(txt))
                            if inner is not None:
                                return inner

        msg_text = _extract_text_from_messages_response(data)
        if isinstance(msg_text, str) and msg_text.strip():
            inner = _as_json_dict(json.loads(msg_text))
            if inner is not None:
                return inner

        output_text = data.get("output_text")
        if isinstance(output_text, str) and output_text.strip():
            inner = _as_json_dict(json.loads(output_text))
            if inner is not None:
                return inner

        return None
    except Exception:
        return None
