# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/extensions/llm_models/claudefandai.py
import json
import os
import time
import uuid
from typing import Any, Optional, cast

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse

app = FastAPI()


def env_first(*names: str, default: str) -> str:
    """执行 `env_first` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        *names (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    for name in names:
        value = os.getenv(name)
        if value:
            return value
    return default


DEFAULT_OPENAI_API_BASE = env_first(
    "JD_UPSTREAM_BASE",
    "OPENAI_API_BASE_GPT_CODEX3",
    "OPENAI_API_BASE_DEFAULT",
    default="http://ai-api.jdcloud.com/v1",
)

DEFAULT_TIMEOUT_SECONDS = float(os.getenv("PROXY_TIMEOUT_SECONDS", "120"))
DEFAULT_CONNECT_TIMEOUT_SECONDS = float(
    os.getenv("PROXY_CONNECT_TIMEOUT_SECONDS", "30")
)
DEFAULT_MAX_RETRIES = int(os.getenv("PROXY_MAX_RETRIES", "2"))
DEFAULT_RETRY_BACKOFF_SECONDS = float(os.getenv("PROXY_RETRY_BACKOFF_SECONDS", "0.8"))
ENABLE_DEBUG_PROXY_META = os.getenv("PROXY_DEBUG_META", "true").lower() in {
    "1",
    "true",
    "yes",
    "on",
}

GLOBAL_DEFAULT_MODEL = os.getenv("MODEL_DEFAULT_ALL", "GPT 5.3-codex")

FORMAT_DEFAULT_MODEL_MAP: dict[str, str] = {
    "claude": os.getenv("MODEL_DEFAULT_CLAUDE", GLOBAL_DEFAULT_MODEL),
    "openai_chat": os.getenv("MODEL_DEFAULT_OPENAI_CHAT", GLOBAL_DEFAULT_MODEL),
    "openai_responses": os.getenv(
        "MODEL_DEFAULT_OPENAI_RESPONSES", GLOBAL_DEFAULT_MODEL
    ),
}

MODEL_ALIASES: dict[str, str] = {
    "gpt 5.3-codex": "GPT 5.3-codex",
    "gpt-5.3-codex": "GPT 5.3-codex",
    "gpt5.3-codex": "GPT 5.3-codex",
    "gpt codex3": "GPT 5.3-codex",
    "gpt-codex3": "GPT 5.3-codex",
    "codex3": "GPT 5.3-codex",
    "gpt 5.3 codex": "GPT 5.3-codex",
}

GPT53_CODEX_BASE = env_first(
    "JD_UPSTREAM_BASE",
    "OPENAI_API_BASE_GPT_CODEX3",
    default="http://ai-api.jdcloud.com/v1",
)

MODEL_PROXY_MAP: dict[str, str] = {
    "GPT 5.3-codex": GPT53_CODEX_BASE,
}

DEFAULT_UPSTREAM_API_KEY = env_first(
    "JD_UPSTREAM_API_KEY",
    "OPENAI_API_KEY_GPT_CODEX3",
    "OPENAI_API_KEY",
    default="",
)

MODEL_API_KEY_MAP: dict[str, str] = {
    "GPT 5.3-codex": env_first(
        "OPENAI_API_KEY_GPT_CODEX3",
        "JD_UPSTREAM_API_KEY",
        "OPENAI_API_KEY",
        default="",
    ),
}


def csv_env_set(name: str) -> set[str]:
    """执行 `csv_env_set` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    raw = os.getenv(name, "")
    return {part.strip() for part in raw.split(",") if part.strip()}


FORMAT_MODEL_ALLOWLIST: dict[str, set[str]] = {
    "claude": csv_env_set("ALLOWLIST_CLAUDE"),
    "openai_chat": csv_env_set("ALLOWLIST_OPENAI_CHAT"),
    "openai_responses": csv_env_set("ALLOWLIST_OPENAI_RESPONSES"),
}

MODEL_DISABLE_RESPONSES = csv_env_set("MODEL_DISABLE_RESPONSES")
MODEL_DISABLE_CLAUDE = csv_env_set("MODEL_DISABLE_CLAUDE")


    return int(time.time() * 1000)
    """执行 `now_ms` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """


def detect_request_format(path: str) -> str:
    """执行 `detect_request_format` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        path (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    request_path = path.strip().lower()
    if request_path.endswith("/v1/messages"):
        return "claude"
    if request_path.endswith("/v1/chat/completions"):
        return "openai_chat"
    if request_path.endswith("/v1/responses"):
        return "openai_responses"
    return "openai_chat"


def get_bearer_from_request(request: Request) -> str:
    """获取bearer from request。自动生成注释，请校验并补充。
    
    Args:
        request (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    auth = request.headers.get("authorization", "")
    if auth.lower().startswith("bearer "):
        return auth[7:].strip()
    return ""


def strip_model_prefix(model: str) -> str:
    """执行 `strip_model_prefix` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        model (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if model.startswith("openai/"):
        return model[len("openai/") :]
    return model


def normalize_model_name(model: Any) -> str:
    """执行 `normalize_model_name` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        model (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not isinstance(model, str):
        return GLOBAL_DEFAULT_MODEL

    normalized = strip_model_prefix(model.strip())
    if not normalized:
        return GLOBAL_DEFAULT_MODEL
    return MODEL_ALIASES.get(normalized.lower(), normalized)


def fallback_model_for(format_name: str) -> str:
    """执行 `fallback_model_for` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        format_name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return normalize_model_name(
        FORMAT_DEFAULT_MODEL_MAP.get(format_name, GLOBAL_DEFAULT_MODEL)
    )


def resolve_model(format_name: str, body: dict[str, Any]) -> str:
    """执行 `resolve_model` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        format_name (Any): 参数说明。
        body (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    requested_model = body.get("model")
    if isinstance(requested_model, str) and requested_model.strip():
        model = normalize_model_name(requested_model)
    else:
        model = fallback_model_for(format_name)

    allowlist = FORMAT_MODEL_ALLOWLIST.get(format_name) or set()
    if allowlist and model not in allowlist:
        model = fallback_model_for(format_name)

    if format_name == "openai_responses" and model in MODEL_DISABLE_RESPONSES:
        model = fallback_model_for("openai_responses")

    if format_name == "claude" and model in MODEL_DISABLE_CLAUDE:
        model = fallback_model_for("claude")

    return model or GLOBAL_DEFAULT_MODEL


    return MODEL_PROXY_MAP.get(model, DEFAULT_OPENAI_API_BASE)
    """执行 `resolve_api_base` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        model (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


def resolve_api_key(model: str, request_bearer: str) -> str:
    """执行 `resolve_api_key` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        model (Any): 参数说明。
        request_bearer (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    model_key = MODEL_API_KEY_MAP.get(model, "").strip()
    if model_key:
        return model_key
    if request_bearer:
        return request_bearer
    return DEFAULT_UPSTREAM_API_KEY


def coerce_int(value: Any) -> int:
    """执行 `coerce_int` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def map_openai_usage(upstream_json: dict[str, Any]) -> dict[str, int]:
    """执行 `map_openai_usage` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upstream_json (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    usage = upstream_json.get("usage")
    if not isinstance(usage, dict):
        usage = {}
    usage = cast(dict[str, Any], usage)

    prompt_tokens = coerce_int(usage.get("input_tokens"))
    completion_tokens = coerce_int(usage.get("output_tokens"))
    total_tokens = coerce_int(usage.get("total_tokens"))

    if total_tokens <= 0:
        total_tokens = prompt_tokens + completion_tokens

    return {
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "total_tokens": total_tokens,
    }


def map_claude_usage(upstream_json: dict[str, Any]) -> dict[str, int]:
    """执行 `map_claude_usage` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upstream_json (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    usage = map_openai_usage(upstream_json)
    return {
        "input_tokens": usage["prompt_tokens"],
        "output_tokens": usage["completion_tokens"],
    }


def parse_json_value(value: Any, default: Any) -> Any:
    """解析json value。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
        default (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, (dict, list)):
        return cast(Any, value)

    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return default
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return default

    return default


def stringify_json_value(value: Any, default: str) -> str:
    """执行 `stringify_json_value` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
        default (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, str):
        return value

    try:
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    except (TypeError, ValueError):
        return default


def stringify_tool_result_content(content: Any) -> str:
    """执行 `stringify_tool_result_content` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        content (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        text = message_content_to_text(content)
        if text:
            return text

    if content is None:
        return ""

    return stringify_json_value(content, "")


def claude_tools_to_responses_tools(tools: Any) -> list[dict[str, Any]]:
    """执行 `claude_tools_to_responses_tools` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        tools (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not isinstance(tools, list):
        return []

    converted: list[dict[str, Any]] = []
    for tool in tools:
        if not isinstance(tool, dict):
            continue

        tool_data = cast(dict[str, Any], tool)

        name = tool_data.get("name")
        if not isinstance(name, str) or not name.strip():
            continue

        item: dict[str, Any] = {
            "type": "function",
            "name": name.strip(),
            "parameters": tool_data.get("input_schema", {}),
        }

        description = tool_data.get("description")
        if isinstance(description, str) and description.strip():
            item["description"] = description

        converted.append(item)

    return converted


def claude_tool_choice_to_responses_tool_choice(value: Any) -> Any:
    """执行 `claude_tool_choice_to_responses_tool_choice` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized == "any":
            return "required"
        if normalized in {"auto", "none", "required"}:
            return normalized
        return None

    if not isinstance(value, dict):
        return None

    choice_data = cast(dict[str, Any], value)

    choice_type = str(choice_data.get("type", "")).strip().lower()
    if choice_type == "auto":
        return "auto"
    if choice_type == "any":
        return "required"
    if choice_type == "none":
        return "none"
    if choice_type != "tool":
        return None

    name = choice_data.get("name")
    if not isinstance(name, str) or not name.strip():
        return None

    return {"type": "function", "name": name.strip()}


def chat_tool_choice_to_responses_tool_choice(value: Any) -> Any:
    """执行 `chat_tool_choice_to_responses_tool_choice` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in {"auto", "none", "required"}:
            return normalized
        return None

    if not isinstance(value, dict):
        return None

    choice_data = cast(dict[str, Any], value)

    choice_type = str(choice_data.get("type", "")).strip().lower()
    if choice_type in {"auto", "none", "required"}:
        return choice_type

    if choice_type != "function":
        return None

    function_data = choice_data.get("function")
    if not isinstance(function_data, dict):
        return None

    function_data = cast(dict[str, Any], function_data)

    name = function_data.get("name")
    if not isinstance(name, str) or not name.strip():
        return None

    return {"type": "function", "name": name.strip()}


def claude_messages_to_openai_messages(
    claude_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """执行 `claude_messages_to_openai_messages` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        claude_data (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    out: list[dict[str, Any]] = []

    system_content = claude_data.get("system")
    if isinstance(system_content, str) and system_content.strip():
        out.append({"role": "system", "content": system_content})

    raw_messages = claude_data.get("messages", [])
    if not isinstance(raw_messages, list):
        return out

    for raw_message in raw_messages:
        if not isinstance(raw_message, dict):
            continue

        raw_message = cast(dict[str, Any], raw_message)

        role = raw_message.get("role")
        if not isinstance(role, str) or not role:
            continue

        content = raw_message.get("content")
        if isinstance(content, list):
            text_parts: list[str] = []
            for block in content:
                if not isinstance(block, dict):
                    continue
                block = cast(dict[str, Any], block)
                if block.get("type") == "text":
                    text_parts.append(str(block.get("text", "")))
            content = "".join(text_parts)

        out.append({"role": role, "content": content})

    return out


def flush_message_parts(
    items: list[dict[str, Any]],
    role: str,
    content_parts: list[dict[str, Any]],
) -> None:
    """执行 `flush_message_parts` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        items (Any): 参数说明。
        role (Any): 参数说明。
        content_parts (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    if not content_parts:
        return

    items.append(
        {
            "role": role,
            "content": list(content_parts),
        }
    )
    content_parts.clear()


def claude_content_blocks_to_responses_items(
    role: str,
    content: Any,
) -> list[dict[str, Any]]:
    """执行 `claude_content_blocks_to_responses_items` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        role (Any): 参数说明。
        content (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(content, str):
        return [
            {
                "role": role,
                "content": [
                    {
                        "type": responses_content_type_for_role(role),
                        "text": content,
                    }
                ],
            }
        ]

    if not isinstance(content, list):
        return []

    items: list[dict[str, Any]] = []
    message_parts: list[dict[str, Any]] = []
    content_type = responses_content_type_for_role(role)

    for block in content:
        if isinstance(block, str):
            message_parts.append({"type": content_type, "text": block})
            continue

        if not isinstance(block, dict):
            continue

        block = cast(dict[str, Any], block)

        block_type = str(block.get("type", "")).strip().lower()
        if block_type == "text":
            message_parts.append(
                {
                    "type": content_type,
                    "text": str(block.get("text", "")),
                }
            )
            continue

        if block_type == "tool_use":
            flush_message_parts(items, role, message_parts)
            tool_id = block.get("id") or f"toolu_{uuid.uuid4().hex}"
            items.append(
                {
                    "type": "function_call",
                    "call_id": str(tool_id),
                    "name": str(block.get("name", "")),
                    "arguments": stringify_json_value(
                        block.get("input", {}),
                        "{}",
                    ),
                }
            )
            continue

        if block_type == "tool_result":
            flush_message_parts(items, role, message_parts)
            tool_use_id = block.get("tool_use_id")
            if not isinstance(tool_use_id, str) or not tool_use_id.strip():
                continue

            items.append(
                {
                    "type": "function_call_output",
                    "call_id": tool_use_id,
                    "output": stringify_tool_result_content(block.get("content")),
                }
            )
            continue

    flush_message_parts(items, role, message_parts)
    return items


def claude_messages_to_responses_input(
    claude_data: dict[str, Any],
) -> list[dict[str, Any]]:
    """执行 `claude_messages_to_responses_input` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        claude_data (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    items: list[dict[str, Any]] = []

    system_content = claude_data.get("system")
    if isinstance(system_content, str) and system_content.strip():
        items.append(
            {
                "role": "system",
                "content": [{"type": "input_text", "text": system_content}],
            }
        )

    raw_messages = claude_data.get("messages", [])
    if not isinstance(raw_messages, list):
        return items

    for raw_message in raw_messages:
        if not isinstance(raw_message, dict):
            continue

        raw_message = cast(dict[str, Any], raw_message)

        role = raw_message.get("role")
        if not isinstance(role, str) or not role:
            continue

        items.extend(
            claude_content_blocks_to_responses_items(
                role,
                raw_message.get("content"),
            )
        )

    return items


def message_content_to_text(content: Any) -> str:
    """执行 `message_content_to_text` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        content (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(content, str):
        return content

    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
                continue
            if not isinstance(item, dict):
                continue

            item_type = item.get("type")
            if item_type in {"text", "input_text", "output_text"}:
                parts.append(str(item.get("text", "")))
                continue

            if "text" in item:
                parts.append(str(item.get("text", "")))

        return "".join(parts)

    if content is None:
        return ""
    return str(content)


def responses_content_type_for_role(role: str) -> str:
    """执行 `responses_content_type_for_role` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        role (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    normalized_role = (role or "user").strip().lower()
    if normalized_role == "assistant":
        return "output_text"
    return "input_text"


def openai_messages_to_responses_input(
    messages: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    """执行 `openai_messages_to_responses_input` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        messages (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    items: list[dict[str, Any]] = []
    for message in messages:
        if not isinstance(message, dict):
            continue

        role = str(message.get("role", "user"))
        text = message_content_to_text(message.get("content"))
        content_type = responses_content_type_for_role(role)
        items.append(
            {
                "role": role,
                "content": [{"type": content_type, "text": text}],
            }
        )
    return items


def extract_text_from_responses_json(upstream_json: dict[str, Any]) -> str:
    """提取text from responses json。自动生成注释，请校验并补充。
    
    Args:
        upstream_json (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    output_text = upstream_json.get("output_text")
    if isinstance(output_text, str) and output_text:
        return output_text

    output = upstream_json.get("output")
    if not isinstance(output, list):
        return ""

    chunks: list[str] = []
    for item in output:
        if not isinstance(item, dict):
            continue

        content = item.get("content")
        if not isinstance(content, list):
            continue

        for block in content:
            if not isinstance(block, dict):
                continue

            if block.get("type") == "output_text":
                text = block.get("text")
                if isinstance(text, str) and text:
                    chunks.append(text)

    return "".join(chunks)


def responses_output_to_claude_content(
    upstream_json: dict[str, Any],
) -> list[dict[str, Any]]:
    """执行 `responses_output_to_claude_content` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upstream_json (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    output = upstream_json.get("output")
    content: list[dict[str, Any]] = []

    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue

            item_type = str(item.get("type", "")).strip().lower()
            if item_type == "message":
                raw_content = item.get("content")
                if not isinstance(raw_content, list):
                    continue

                for block in raw_content:
                    if not isinstance(block, dict):
                        continue

                    if block.get("type") != "output_text":
                        continue

                    content.append(
                        {
                            "type": "text",
                            "text": str(block.get("text", "")),
                        }
                    )
                continue

            if item_type == "function_call":
                content.append(
                    {
                        "type": "tool_use",
                        "id": str(
                            item.get("call_id")
                            or item.get("id")
                            or f"toolu_{uuid.uuid4().hex}"
                        ),
                        "name": str(item.get("name", "")),
                        "input": parse_json_value(item.get("arguments"), {}),
                    }
                )

    if content:
        return content

    text = extract_text_from_responses_json(upstream_json)
    if text:
        return [{"type": "text", "text": text}]
    return []


def responses_output_to_chat_message(
    upstream_json: dict[str, Any],
) -> tuple[str | None, list[dict[str, Any]]]:
    """执行 `responses_output_to_chat_message` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upstream_json (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    output = upstream_json.get("output")
    text_chunks: list[str] = []
    tool_calls: list[dict[str, Any]] = []

    if isinstance(output, list):
        for item in output:
            if not isinstance(item, dict):
                continue

            item_type = str(item.get("type", "")).strip().lower()
            if item_type == "message":
                raw_content = item.get("content")
                if not isinstance(raw_content, list):
                    continue

                for block in raw_content:
                    if not isinstance(block, dict):
                        continue
                    if block.get("type") == "output_text":
                        text_chunks.append(str(block.get("text", "")))
                continue

            if item_type == "function_call":
                tool_calls.append(
                    {
                        "id": str(
                            item.get("call_id")
                            or item.get("id")
                            or f"call_{uuid.uuid4().hex}"
                        ),
                        "type": "function",
                        "function": {
                            "name": str(item.get("name", "")),
                            "arguments": stringify_json_value(
                                item.get("arguments", "{}"),
                                "{}",
                            ),
                        },
                    }
                )

    text = "".join(text_chunks)
    if not text:
        text = extract_text_from_responses_json(upstream_json)
    return text or None, tool_calls


def resolve_claude_stop_reason(
    upstream_json: dict[str, Any],
    content: list[dict[str, Any]],
) -> str:
    """执行 `resolve_claude_stop_reason` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        upstream_json (Any): 参数说明。
        content (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if any(item.get("type") == "tool_use" for item in content):
        return "tool_use"

    status = str(upstream_json.get("status", "")).strip().lower()
    if status == "incomplete":
        return "max_tokens"

    return "end_turn"


def make_claude_stream_state() -> dict[str, Any]:
    """执行 `make_claude_stream_state` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "message_id": f"msg_{uuid.uuid4().hex}",
        "blocks_by_key": {},
        "block_order": [],
        "stop_reason": None,
        "finished": False,
    }


def ensure_claude_stream_block(
    state: dict[str, Any],
    key: str,
    kind: str,
    *,
    tool_id: str = "",
    tool_name: str = "",
) -> dict[str, Any]:
    """执行 `ensure_claude_stream_block` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        state (Any): 参数说明。
        key (Any): 参数说明。
        kind (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    blocks = state["blocks_by_key"]
    block = blocks.get(key)
    if block:
        if tool_id and not block.get("tool_id"):
            block["tool_id"] = tool_id
        if tool_name and not block.get("tool_name"):
            block["tool_name"] = tool_name
        return block

    block = {
        "claude_index": len(state["block_order"]),
        "kind": kind,
        "started": False,
        "closed": False,
        "saw_delta": False,
        "tool_id": tool_id,
        "tool_name": tool_name,
    }
    blocks[key] = block
    state["block_order"].append(key)
    return block


def register_claude_stream_block_alias(
    state: dict[str, Any],
    source_key: str,
    alias_key: str,
) -> None:
    """执行 `register_claude_stream_block_alias` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        state (Any): 参数说明。
        source_key (Any): 参数说明。
        alias_key (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    if source_key == alias_key:
        return

    block = state["blocks_by_key"].get(source_key)
    if not block:
        return

    state["blocks_by_key"][alias_key] = block


def stream_block_key(payload: dict[str, Any], item: Any = None) -> str:
    """执行 `stream_block_key` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        payload (Any): 参数说明。
        item (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    item_id = ""
    if isinstance(item, dict):
        raw_item_id = item.get("id")
        if isinstance(raw_item_id, str) and raw_item_id.strip():
            item_id = raw_item_id.strip()

    if item_id:
        return f"item:{item_id}"

    output_index = payload.get("output_index")
    if isinstance(output_index, int):
        return f"index:{output_index}"

    payload_item_id = payload.get("item_id")
    if isinstance(payload_item_id, str) and payload_item_id.strip():
        return f"item:{payload_item_id.strip()}"

    return f"fallback:{len(payload)}:{uuid.uuid4().hex}"


def claude_stream_start_event(state: dict[str, Any]) -> str:
    """执行 `claude_stream_start_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        state (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    payload = {
        "type": "message_start",
        "message": {
            "id": state["message_id"],
            "type": "message",
            "role": "assistant",
            "content": [],
        },
    }
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def claude_stream_block_start_event(block: dict[str, Any]) -> str:
    """执行 `claude_stream_block_start_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        block (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if block["kind"] == "tool_use":
        content_block = {
            "type": "tool_use",
            "id": block.get("tool_id") or f"toolu_{uuid.uuid4().hex}",
            "name": block.get("tool_name", ""),
            "input": {},
        }
    else:
        content_block = {"type": "text", "text": ""}

    payload = {
        "type": "content_block_start",
        "index": block["claude_index"],
        "content_block": content_block,
    }
    block["started"] = True
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def claude_stream_block_delta_event(
    block: dict[str, Any],
    delta_type: str,
    value: str,
) -> str:
    """执行 `claude_stream_block_delta_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        block (Any): 参数说明。
        delta_type (Any): 参数说明。
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if delta_type == "input_json_delta":
        delta = {"type": delta_type, "partial_json": value}
    else:
        delta = {"type": delta_type, "text": value}

    block["saw_delta"] = True
    payload = {
        "type": "content_block_delta",
        "index": block["claude_index"],
        "delta": delta,
    }
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def claude_stream_block_stop_event(block: dict[str, Any]) -> str:
    """执行 `claude_stream_block_stop_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        block (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    block["closed"] = True
    payload = {
        "type": "content_block_stop",
        "index": block["claude_index"],
    }
    return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"


def claude_stream_finish_events(
    state: dict[str, Any],
    response_obj: dict[str, Any] | None = None,
) -> list[str]:
    """执行 `claude_stream_finish_events` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        state (Any): 参数说明。
        response_obj (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if state.get("finished"):
        return []

    events: list[str] = []
    for key in state["block_order"]:
        block = state["blocks_by_key"][key]
        if block.get("started") and not block.get("closed"):
            events.append(claude_stream_block_stop_event(block))

    response_data = response_obj if isinstance(response_obj, dict) else {}
    stop_reason = state.get("stop_reason") or "end_turn"
    message_delta = {
        "type": "message_delta",
        "delta": {"stop_reason": stop_reason},
        "usage": map_claude_usage(response_data),
    }
    events.append(f"data: {json.dumps(message_delta, ensure_ascii=False)}\n\n")
    events.append(final_stream_tail("claude"))
    state["finished"] = True
    return events


def transform_responses_event_to_claude_events(
    payload: dict[str, Any],
    state: dict[str, Any],
) -> list[str]:
    """执行 `transform_responses_event_to_claude_events` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        payload (Any): 参数说明。
        state (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    events: list[str] = []
    event_type = str(payload.get("type", "")).strip().lower()

    if event_type == "response.output_item.added":
        item = payload.get("item")
        if not isinstance(item, dict):
            return events

        item_type = str(item.get("type", "")).strip().lower()
        key = stream_block_key(payload, item)
        index_key = stream_block_key(payload)
        if item_type == "function_call":
            block = ensure_claude_stream_block(
                state,
                key,
                "tool_use",
                tool_id=str(item.get("call_id") or item.get("id") or ""),
                tool_name=str(item.get("name", "")),
            )
            register_claude_stream_block_alias(state, key, index_key)
            if not block["started"]:
                events.append(claude_stream_block_start_event(block))
            state["stop_reason"] = "tool_use"
            return events

        if item_type == "message":
            ensure_claude_stream_block(state, key, "text")
            register_claude_stream_block_alias(state, key, index_key)
        return events

    if event_type == "response.content_part.added":
        part = payload.get("part")
        if not isinstance(part, dict) or part.get("type") != "output_text":
            return events

        key = stream_block_key(payload)
        block = ensure_claude_stream_block(state, key, "text")
        if not block["started"]:
            events.append(claude_stream_block_start_event(block))
        return events

    if event_type == "response.output_text.delta":
        key = stream_block_key(payload)
        block = ensure_claude_stream_block(state, key, "text")
        if not block["started"]:
            events.append(claude_stream_block_start_event(block))

        delta_text = str(payload.get("delta", "") or "")
        if delta_text:
            events.append(
                claude_stream_block_delta_event(
                    block,
                    "text_delta",
                    delta_text,
                )
            )
        return events

    if event_type == "response.function_call_arguments.delta":
        item = payload.get("item")
        key = stream_block_key(
            payload,
            item if isinstance(item, dict) else None,
        )
        block = ensure_claude_stream_block(state, key, "tool_use")
        if isinstance(item, dict):
            tool_id = item.get("call_id") or item.get("id")
            if isinstance(tool_id, str) and tool_id.strip():
                block["tool_id"] = tool_id
            tool_name = item.get("name")
            if isinstance(tool_name, str) and tool_name.strip():
                block["tool_name"] = tool_name

        if not block["started"]:
            events.append(claude_stream_block_start_event(block))

        delta_text = str(payload.get("delta", "") or "")
        if delta_text:
            events.append(
                claude_stream_block_delta_event(
                    block,
                    "input_json_delta",
                    delta_text,
                )
            )
        state["stop_reason"] = "tool_use"
        return events

    if event_type == "response.output_item.done":
        item = payload.get("item")
        key = stream_block_key(
            payload,
            item if isinstance(item, dict) else None,
        )
        block = state["blocks_by_key"].get(key)
        if not block:
            return events

        if block["kind"] == "tool_use" and not block["saw_delta"]:
            arguments = ""
            if isinstance(item, dict):
                arguments = stringify_json_value(
                    item.get("arguments", {}),
                    "{}",
                )
            if arguments:
                if not block["started"]:
                    events.append(claude_stream_block_start_event(block))
                events.append(
                    claude_stream_block_delta_event(
                        block,
                        "input_json_delta",
                        arguments,
                    )
                )
            state["stop_reason"] = "tool_use"

        if block["started"] and not block["closed"]:
            events.append(claude_stream_block_stop_event(block))
        return events

    if event_type == "response.completed":
        response_obj = payload.get("response")
        return claude_stream_finish_events(state, response_obj)

    return events


def build_upstream_request(
    format_name: str,
    body: dict[str, Any],
    model: str,
) -> tuple[str, dict[str, Any], bool]:
    """构建upstream request。自动生成注释，请校验并补充。
    
    Args:
        format_name (Any): 参数说明。
        body (Any): 参数说明。
        model (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    stream = bool(body.get("stream", False))
    payload: dict[str, Any] = {"model": model, "stream": stream}

    if format_name == "openai_responses":
        payload.update(dict(body))
        payload["model"] = model
        payload["stream"] = stream
        payload.setdefault("input", body.get("input", ""))
        return "/responses", payload, stream

    if format_name == "openai_chat":
        messages = body.get("messages", [])
        if not isinstance(messages, list):
            messages = []

        payload["input"] = openai_messages_to_responses_input(messages)
        if "tools" in body:
            payload["tools"] = body.get("tools")
        tool_choice = chat_tool_choice_to_responses_tool_choice(body.get("tool_choice"))
        if tool_choice is not None:
            payload["tool_choice"] = tool_choice
        if "temperature" in body:
            payload["temperature"] = body.get("temperature")
        if "max_tokens" in body:
            payload["max_output_tokens"] = body.get("max_tokens")
        if "top_p" in body:
            payload["top_p"] = body.get("top_p")
        return "/responses", payload, stream

    payload["input"] = claude_messages_to_responses_input(body)
    tools = claude_tools_to_responses_tools(body.get("tools"))
    if tools:
        payload["tools"] = tools
    tool_choice = claude_tool_choice_to_responses_tool_choice(body.get("tool_choice"))
    if tool_choice is not None:
        payload["tool_choice"] = tool_choice
    if "temperature" in body:
        payload["temperature"] = body.get("temperature")
    if "max_tokens" in body:
        try:
            payload["max_output_tokens"] = min(int(body.get("max_tokens") or 512), 512)
        except (TypeError, ValueError):
            payload["max_output_tokens"] = 512
    if "top_p" in body:
        payload["top_p"] = body.get("top_p")
    return "/responses", payload, stream


def transform_non_stream_response_for_client(
    format_name: str,
    upstream_json: dict[str, Any],
    model: str,
) -> dict[str, Any]:
    """执行 `transform_non_stream_response_for_client` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        format_name (Any): 参数说明。
        upstream_json (Any): 参数说明。
        model (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if format_name == "openai_responses":
        return upstream_json

    if format_name == "openai_chat":
        text, tool_calls = responses_output_to_chat_message(upstream_json)
        finish_reason = "tool_calls" if tool_calls else "stop"
        return {
            "id": upstream_json.get("id", f"chatcmpl-{uuid.uuid4().hex}"),
            "object": "chat.completion",
            "created": int(time.time()),
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": text,
                        **({"tool_calls": tool_calls} if tool_calls else {}),
                    },
                    "finish_reason": finish_reason,
                }
            ],
            "usage": map_openai_usage(upstream_json),
        }

    content = responses_output_to_claude_content(upstream_json)
    return {
        "id": upstream_json.get("id", f"msg_{uuid.uuid4().hex}"),
        "type": "message",
        "role": "assistant",
        "model": model,
        "content": content,
        "stop_reason": resolve_claude_stop_reason(upstream_json, content),
        "usage": map_claude_usage(upstream_json),
    }


def transform_stream_line_for_client(
    format_name: str,
    line: str,
) -> Optional[str]:
    """执行 `transform_stream_line_for_client` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        format_name (Any): 参数说明。
        line (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not line or not line.startswith("data: "):
        return None

    if line.strip() == "data: [DONE]":
        return None

    try:
        payload = json.loads(line[6:])
    except json.JSONDecodeError:
        return None

    event_type = payload.get("type")
    delta_text = ""
    if event_type == "response.output_text.delta":
        delta_text = str(payload.get("delta", "") or "")
    elif event_type == "response.completed":
        response_obj = payload.get("response")
        if isinstance(response_obj, dict):
            delta_text = extract_text_from_responses_json(response_obj)

    if format_name == "openai_responses":
        return f"{line}\n\n"

    if not delta_text:
        return None

    if format_name == "openai_chat":
        chat_delta = {
            "id": f"chatcmpl_chunk_{uuid.uuid4().hex}",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "choices": [
                {
                    "index": 0,
                    "delta": {"content": delta_text},
                    "finish_reason": None,
                }
            ],
        }
        return f"data: {json.dumps(chat_delta, ensure_ascii=False)}\n\n"

    claude_event = {
        "type": "content_block_delta",
        "index": 0,
        "delta": {"type": "text_delta", "text": delta_text},
    }
    return f"data: {json.dumps(claude_event, ensure_ascii=False)}\n\n"


def final_stream_tail(format_name: str) -> str:
    """执行 `final_stream_tail` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        format_name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if format_name == "claude":
        payload = {"type": "message_stop"}
        return f"data: {json.dumps(payload, ensure_ascii=False)}\n\n"
    return "data: [DONE]\n\n"


def build_proxy_meta(
    request_id: str,
    format_name: str,
    model: str,
    api_base: str,
    upstream_path: str,
    started_ms: int,
) -> dict[str, Any]:
    """构建proxy meta。自动生成注释，请校验并补充。
    
    Args:
        request_id (Any): 参数说明。
        format_name (Any): 参数说明。
        model (Any): 参数说明。
        api_base (Any): 参数说明。
        upstream_path (Any): 参数说明。
        started_ms (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "request_id": request_id,
        "format": format_name,
        "model": model,
        "proxy_base": api_base,
        "upstream_path": upstream_path,
        "started_ms": started_ms,
        "elapsed_ms": max(0, now_ms() - started_ms),
    }


def stringify_metadata_value(value: Any) -> str:
    """执行 `stringify_metadata_value` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if isinstance(value, str):
        return value
    if value is None:
        return ""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, (int, float)):
        return str(value)
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def sanitize_metadata(metadata: Any) -> dict[str, str]:
    """执行 `sanitize_metadata` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        metadata (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not isinstance(metadata, dict):
        return {}

    sanitized: dict[str, str] = {}
    for key, value in metadata.items():
        sanitized[str(key)] = stringify_metadata_value(value)
    return sanitized


async def asyncio_sleep(seconds: float) -> None:
    """执行 `asyncio_sleep` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        seconds (Any): 参数说明。
    
    Returns:
        None: 无返回值。
    """
    import asyncio

    await asyncio.sleep(max(0.0, seconds))


async def post_with_retry(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    max_retries: int,
    backoff_seconds: float,
) -> httpx.Response:
    """执行 `post_with_retry` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        client (Any): 参数说明。
        url (Any): 参数说明。
        payload (Any): 参数说明。
        headers (Any): 参数说明。
        max_retries (Any): 参数说明。
        backoff_seconds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    last_exc: Optional[Exception] = None
    for attempt in range(max_retries + 1):
        try:
            return await client.post(url, json=payload, headers=headers)
        except Exception as exc:
            last_exc = exc
            if attempt >= max_retries:
                raise
            await asyncio_sleep(backoff_seconds * (2**attempt))

    if last_exc:
        raise last_exc
    raise RuntimeError("unknown_retry_error")


async def call_upstream_stream(
    api_base: str,
    path: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    format_name: str,
    max_retries: int,
    backoff_seconds: float,
):
    """执行 `call_upstream_stream` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        api_base (Any): 参数说明。
        path (Any): 参数说明。
        payload (Any): 参数说明。
        headers (Any): 参数说明。
        format_name (Any): 参数说明。
        max_retries (Any): 参数说明。
        backoff_seconds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    timeout = httpx.Timeout(
        DEFAULT_TIMEOUT_SECONDS,
        connect=DEFAULT_CONNECT_TIMEOUT_SECONDS,
    )
    last_error: Optional[Exception] = None
    claude_state = make_claude_stream_state() if format_name == "claude" else None

    for attempt in range(max_retries + 1):
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream(
                    "POST",
                    f"{api_base}{path}",
                    json=payload,
                    headers=headers,
                ) as response:
                    if response.status_code >= 400:
                        body_text = await response.aread()
                        error_payload = {
                            "error": "upstream_stream_failed",
                            "status_code": response.status_code,
                            "detail": body_text.decode(
                                "utf-8",
                                errors="replace",
                            ),
                        }
                        error_data = json.dumps(
                            error_payload,
                            ensure_ascii=False,
                        )
                        yield f"data: {error_data}\n\n"
                        return

                    if format_name == "claude":
                        assert claude_state is not None
                        yield claude_stream_start_event(claude_state)

                    async for line in response.aiter_lines():
                        if format_name == "claude":
                            assert claude_state is not None
                            if not line or not line.startswith("data: "):
                                continue

                            if line.strip() == "data: [DONE]":
                                continue

                            try:
                                payload = json.loads(line[6:])
                            except json.JSONDecodeError:
                                continue

                            transformed_events = (
                                transform_responses_event_to_claude_events(
                                    payload,
                                    claude_state,
                                )
                            )
                            for event in transformed_events:
                                yield event
                            continue

                        output = transform_stream_line_for_client(
                            format_name,
                            line,
                        )
                        if output:
                            yield output

                    if format_name == "claude":
                        assert claude_state is not None
                        for event in claude_stream_finish_events(claude_state):
                            yield event
                    else:
                        yield final_stream_tail(format_name)
                    return
        except Exception as exc:
            last_error = exc
            if attempt >= max_retries:
                break
            await asyncio_sleep(backoff_seconds * (2**attempt))

    error_payload = {
        "error": "upstream_stream_exception",
        "detail": str(last_error) if last_error else "unknown",
    }
    yield f"data: {json.dumps(error_payload, ensure_ascii=False)}\n\n"


async def call_upstream_json(
    api_base: str,
    path: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    max_retries: int,
    backoff_seconds: float,
) -> tuple[int, dict[str, Any] | str]:
    """执行 `call_upstream_json` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        api_base (Any): 参数说明。
        path (Any): 参数说明。
        payload (Any): 参数说明。
        headers (Any): 参数说明。
        max_retries (Any): 参数说明。
        backoff_seconds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    timeout = httpx.Timeout(
        DEFAULT_TIMEOUT_SECONDS,
        connect=DEFAULT_CONNECT_TIMEOUT_SECONDS,
    )
    async with httpx.AsyncClient(timeout=timeout) as client:
        response = await post_with_retry(
            client=client,
            url=f"{api_base}{path}",
            payload=payload,
            headers=headers,
            max_retries=max_retries,
            backoff_seconds=backoff_seconds,
        )
        try:
            return response.status_code, response.json()
        except Exception:
            return response.status_code, response.text


@app.get("/health")
async def health() -> dict[str, str]:
    """执行 `health` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {"status": "ok"}


@app.get("/healthz")
async def healthz() -> dict[str, Any]:
    """执行 `healthz` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {"ok": True, "service": "claudefandai", "ts": now_ms()}


@app.get("/proxy/meta")
async def proxy_meta() -> dict[str, Any]:
    """执行 `proxy_meta` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "ok": True,
        "default_api_base": DEFAULT_OPENAI_API_BASE,
        "global_default_model": GLOBAL_DEFAULT_MODEL,
        "format_default_model_map": FORMAT_DEFAULT_MODEL_MAP,
        "model_aliases": MODEL_ALIASES,
        "model_proxy_map": MODEL_PROXY_MAP,
        "fallback_proxy_base": GPT53_CODEX_BASE,
        "forced_upstream_api": "/responses",
        "allowlist": {
            name: sorted(values) for name, values in FORMAT_MODEL_ALLOWLIST.items()
        },
        "disable_matrix": {
            "responses": sorted(MODEL_DISABLE_RESPONSES),
            "claude": sorted(MODEL_DISABLE_CLAUDE),
        },
        "timeouts": {
            "timeout_seconds": DEFAULT_TIMEOUT_SECONDS,
            "connect_timeout_seconds": DEFAULT_CONNECT_TIMEOUT_SECONDS,
        },
        "retries": {
            "max_retries": DEFAULT_MAX_RETRIES,
            "retry_backoff_seconds": DEFAULT_RETRY_BACKOFF_SECONDS,
        },
    }


@app.post("/v1/messages")
@app.post("/v1/chat/completions")
@app.post("/v1/responses")
async def universal_proxy(request: Request):
    """执行 `universal_proxy` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        request (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    started_ms = now_ms()
    request_id = request.headers.get("x-request-id", "").strip()
    if not request_id:
        request_id = uuid.uuid4().hex

    try:
        body = await request.json()
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={
                "error": "invalid_json",
                "detail": str(exc),
                "request_id": request_id,
            },
        )

    format_name = detect_request_format(str(request.url.path))
    model = resolve_model(format_name, body)
    api_base = resolve_api_base(model)
    upstream_path, upstream_payload, stream = build_upstream_request(
        format_name,
        body,
        model,
    )

    bearer_from_request = get_bearer_from_request(request)
    api_key = resolve_api_key(model, bearer_from_request)
    proxy_info = build_proxy_meta(
        request_id,
        format_name,
        model,
        api_base,
        upstream_path,
        started_ms,
    )

    if not api_key:
        return JSONResponse(
            status_code=401,
            content={
                "error": "missing_api_key",
                "detail": (
                    "未找到可用 API Key（模型专属、请求头、"
                    "JD_UPSTREAM_API_KEY、OPENAI_API_KEY 均为空）"
                ),
                "request_id": request_id,
                "_proxy": proxy_info,
            },
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "x-request-id": request_id,
    }

    metadata = sanitize_metadata(upstream_payload.get("metadata"))
    metadata.update(
        {
            "proxy_format": format_name,
            "proxy_model": model,
            "proxy_base": api_base,
            "proxy_upstream_path": upstream_path,
            "proxy_request_id": request_id,
            "proxy_global_default_model": GLOBAL_DEFAULT_MODEL,
            "proxy_forced_responses": "true",
        }
    )
    upstream_payload["metadata"] = metadata

    if stream:
        return StreamingResponse(
            call_upstream_stream(
                api_base=api_base,
                path=upstream_path,
                payload=upstream_payload,
                headers=headers,
                format_name=format_name,
                max_retries=DEFAULT_MAX_RETRIES,
                backoff_seconds=DEFAULT_RETRY_BACKOFF_SECONDS,
            ),
            media_type="text/event-stream",
            headers={"x-request-id": request_id},
        )

    try:
        status_code, upstream_result = await call_upstream_json(
            api_base=api_base,
            path=upstream_path,
            payload=upstream_payload,
            headers=headers,
            max_retries=DEFAULT_MAX_RETRIES,
            backoff_seconds=DEFAULT_RETRY_BACKOFF_SECONDS,
        )
    except Exception as exc:
        return JSONResponse(
            status_code=502,
            content={
                "error": "upstream_request_failed",
                "detail": str(exc),
                "_proxy": proxy_info,
            },
            headers={"x-request-id": request_id},
        )

    if status_code >= 400:
        if isinstance(upstream_result, dict):
            error_content = dict(upstream_result)
        else:
            error_content = {
                "error": {
                    "message": str(upstream_result),
                }
            }

        if ENABLE_DEBUG_PROXY_META:
            error_content["_proxy"] = proxy_info

        return JSONResponse(
            status_code=status_code,
            content=error_content,
            headers={"x-request-id": request_id},
        )

    if isinstance(upstream_result, dict):
        transformed = transform_non_stream_response_for_client(
            format_name,
            upstream_result,
            model=model,
        )
        if ENABLE_DEBUG_PROXY_META:
            transformed["_proxy"] = dict(proxy_info)
            transformed["_proxy"]["forced_responses"] = True
        return JSONResponse(
            status_code=status_code,
            content=transformed,
            headers={"x-request-id": request_id},
        )

    content: dict[str, Any] = {
        "error": "invalid_upstream_response",
        "text": str(upstream_result),
    }
    if ENABLE_DEBUG_PROXY_META:
        content["_proxy"] = dict(proxy_info)
        content["_proxy"]["forced_responses"] = True
    return JSONResponse(
        status_code=status_code,
        content=content,
        headers={"x-request-id": request_id},
    )


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="127.0.0.1", port=8181)
