from __future__ import annotations

from typing import Any
import json
import os
import random
import re
import socket
import time
import urllib.error
import urllib.request
import logging


class AbJudgeError(RuntimeError):
    """自定义异常：A/B 判定调用最终失败时抛出。

    Attributes:
        code: 供上层识别的错误代码（如 'ab_judge_http_error' 等，含详细信息）
        preview: 可选的响应预览文本，便于诊断
    """

    def __init__(
        self, message: str, *, code: str | None = None, preview: str | None = None
    ):
        super().__init__(message)
        self.code = code
        self.preview = preview


"""llm_adapter: 解析 LLM 返回并驱动调音 Agent 的辅助函数集合。

包含：
- 环境变量加载（.env）
- 从文本提取 JSON（首个/最后一个）
- 将 LLM 返回解析为结构化 profile 或工具调用
- 简单的 A/B 音频判定接口包装
"""

logger = logging.getLogger("audio_agent.api.tune.llm_adapter")


def maybe_load_env_file() -> None:
    """尝试在当前文件路径向上查找 `.env` 并加载到 `os.environ`。

    只在未设置常用密钥（如 `LLM_API_KEY` 或 `OPENAI_API_KEY`）时生效。
    该函数尽量容错，任何异常都以静默方式忽略。
    """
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
    """从给定文本中定位并返回第一个完整的 JSON 对象字符串。

    支持跳过字符串内的花括号，正确处理转义。
    返回匹配到的子串或 `None`。
    """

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
    """从文本末尾向前搜索最后一个完整的 JSON 对象并返回其字符串。

    此实现会尝试解析候选字符串以确认它是合法的 JSON 对象。
    返回匹配到的子串或 `None`。
    """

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
    """尝试从 LLM 返回的文本中解析出首个 JSON 对象并返回为 dict。

    支持：直接 JSON、Markdown fenced JSON、文本中包含 JSON 子串的场景。
    若无法解析到 dict，则抛出 `ValueError("llm_content_not_json_object")`。
    """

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


def parse_llm_profile_from_text(content: str) -> dict[str, Any] | None:
    """从非结构化文本中基于别名表提取若干数值型 profile 字段。

    返回包含提取字段的 dict（并带上简短 `thought`），若未匹配到数值则返回 `None`。
    """

    text = str(content or "").strip()
    if not text:
        return None

    alias_map = {
        "gain_db": ["gain_db", "gain", "增益"],
        "compressor_ratio": ["compressor_ratio", "ratio", "压缩比"],
        "compressor_threshold_db": [
            "compressor_threshold_db",
            "threshold_db",
            "threshold",
            "压缩阈值",
            "阈值",
        ],
        "eq_low_db": ["eq_low_db", "eq_low", "low_eq", "低频eq", "低频"],
        "eq_presence_db": [
            "eq_presence_db",
            "presence",
            "presence_eq",
            "中高频",
            "存在感",
        ],
    }

    parsed: dict[str, Any] = {"thought": text[:400]}
    matched_count = 0

    for key, aliases in alias_map.items():
        value: float | None = None
        for alias in aliases:
            pattern = (
                rf"(?:^|[\s,;，；]){re.escape(alias)}\s*[:=：]\s*(-?\d+(?:\.\d+)?)"
            )
            match = re.search(pattern, text, flags=re.IGNORECASE)
            if match:
                try:
                    value = float(match.group(1))
                    break
                except Exception:
                    continue
        if value is not None:
            parsed[key] = value
            matched_count += 1

    if matched_count == 0:
        return None
    return parsed


def _extract_json_from_html_pre(text: str) -> str | None:
    """尝试从 HTML 文本中 `<pre>` 标签抽取出包裹的 JSON 对象字符串。

    主要用于某些错误页面将 JSON 放在 `<pre>` 内的情况。
    """

    m = re.search(
        r"<pre[^>]*>\s*(\{.*?\})\s*</pre>", text, flags=re.IGNORECASE | re.DOTALL
    )
    if not m:
        return None
    candidate = m.group(1).strip()
    try:
        obj = json.loads(candidate)
        if isinstance(obj, dict):
            return candidate
    except Exception:
        return None
    return None


def extract_llm_message_content(response_text: str) -> str:
    """从完整的 HTTP 响应体中提取 LLM 实际输出文本。

    支持多种响应形态：原始 JSON（含 `choices`）、`output_text` 字段，
    或 HTML 包裹的 `<pre>{...}</pre>`。若无法识别为结构化返回，原样返回。
    """

    text = str(response_text or "").strip()
    if not text:
        raise ValueError("empty_llm_http_body")

    if "<html" in text.lower():
        pre_json = _extract_json_from_html_pre(text)
        if pre_json:
            text = pre_json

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
                parts = []
                for item in content:
                    if isinstance(item, dict):
                        part = item.get("text")
                        if isinstance(part, str):
                            parts.append(part)
                joined = "".join(parts).strip()
                if joined:
                    return joined
        maybe_text = first.get("text") if isinstance(first, dict) else None
        if isinstance(maybe_text, str) and maybe_text.strip():
            return maybe_text

    output_text = raw.get("output_text")
    if isinstance(output_text, str) and output_text.strip():
        return output_text

    return json.dumps(raw, ensure_ascii=False)


def _sanitize_thought_short(text: str, max_len: int = 120) -> str:
    """压缩并清理 LLM 返回的 `thought` 字段以便记录与展示。

    - 将多空白归一为单空格
    - 空内容替换为友好提示
    - 超长时截断并加省略号
    """

    s = re.sub(r"\s+", " ", str(text or "")).strip()
    if not s:
        return "LLM 已返回，但未提供有效推理。"
    if len(s) > max_len:
        return s[: max_len - 1] + "…"
    return s


def _elapsed_ms(started: float) -> float:
    """返回从 started 到当前的毫秒耗时（保留两位小数）。"""
    return round((time.perf_counter() - started) * 1000.0, 2)


def _clamp_01(value: Any, default: float = 0.0) -> float:
    """将输入尽量转换为 float 并钳制到 [0,1]。"""
    try:
        v = float(value)
    except Exception:
        v = float(default)
    return max(0.0, min(1.0, v))


def _response_preview(content: str, response_text: str, max_len: int = 280) -> str:
    """构造响应预览文本：优先 content，其次原始 response_text。"""
    preview_source = content if str(content or "").strip() else response_text
    return re.sub(r"\s+", " ", str(preview_source or "")).strip()[:max_len] or "<empty>"


def _response_full_for_log(content: str, response_text: str, max_len: int = 50000) -> str:
    """构造“尽可能完整”的日志输出文本（仍做上限保护，避免日志爆炸）。"""
    source = content if str(content or "").strip() else response_text
    normalized = re.sub(r"\r\n?", "\n", str(source or ""))
    if len(normalized) <= max_len:
        return normalized
    return normalized[:max_len] + "\n...[truncated]"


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
    """构造统一的数值回退结果结构。"""
    fallback = numeric_step_fn(profile, features, target_center_db)
    return {
        "next_profile": fallback,
        "thought": thought,
        "tool_name": "numeric",
        "tool_args": {},
        "llm_used": False,
        "elapsed_ms": _elapsed_ms(started),
        "error_code": error_code,
    }


def _build_ab_judge_output(
    *,
    parsed: dict[str, Any],
    started: float,
    model_name: str,
    call_url: str,
    call_tag: str,
) -> dict[str, Any]:
    """将 LLM A/B 判定 JSON 归一化为对外稳定返回格式。"""
    winner = str(parsed.get("winner") or "").strip().lower()
    if winner not in {"before", "after", "tie"}:
        raise ValueError("ab_judge_invalid_winner")

    reason = _sanitize_thought_short(str(parsed.get("reason") or ""), max_len=240)
    scores = parsed.get("scores")
    if not isinstance(scores, dict):
        scores = {}

    return {
        "winner": winner,
        "confidence": round(_clamp_01(parsed.get("confidence", 0.0)), 4),
        "reason": reason,
        "scores": {
            "before": round(_clamp_01(scores.get("before", 0.0)), 4),
            "after": round(_clamp_01(scores.get("after", 0.0)), 4),
        },
        "elapsed_ms": _elapsed_ms(started),
        "model": model_name,
        "api_url": call_url,
        "request_shape": call_tag,
    }


def _build_ab_judge_payloads(
    *,
    model_name: str,
    user_prompt: str,
    user_prompt_text_fallback: str,
    before_audio_base64: str,
    after_audio_base64: str,
    mime_type: str,
) -> dict[str, dict[str, Any]]:
    """构建 A/B 判定所需的多种请求 payload。"""
    audio_format = mime_type.split("/")[-1]
    system_prompt = _ab_judge_system_prompt()

    messages_audio_url = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "audio_url",
                        "audio_url": {
                            "url": f"data:{mime_type};base64,{before_audio_base64}"
                        },
                    },
                    {
                        "type": "audio_url",
                        "audio_url": {
                            "url": f"data:{mime_type};base64,{after_audio_base64}"
                        },
                    },
                ],
            },
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }

    messages_input_audio = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": before_audio_base64,
                            "format": audio_format,
                        },
                    },
                    {
                        "type": "input_audio",
                        "input_audio": {
                            "data": after_audio_base64,
                            "format": audio_format,
                        },
                    },
                ],
            },
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }

    text_only = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt_text_fallback},
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }

    return {
        "messages.audio_url": messages_audio_url,
        "messages.input_audio": messages_input_audio,
        "chat_completions.input_audio": messages_input_audio,
        "chat_completions.text_only_meta": text_only,
    }


def _build_ab_judge_candidate_calls(
    api_url: str,
    payloads: dict[str, dict[str, Any]],
) -> list[tuple[str, dict[str, Any], str]]:
    """按 URL 形态生成 A/B 判定的候选调用序列。"""
    calls: list[tuple[str, dict[str, Any], str]] = [
        (api_url, payloads["messages.audio_url"], "messages.audio_url"),
        (api_url, payloads["messages.input_audio"], "messages.input_audio"),
    ]

    if "/v1/messages" in api_url:
        cc_url = api_url.replace("/v1/messages", "/v1/chat/completions")
        calls.append(
            (
                cc_url,
                payloads["chat_completions.input_audio"],
                "chat_completions.input_audio",
            )
        )
        calls.append(
            (
                cc_url,
                payloads["chat_completions.text_only_meta"],
                "chat_completions.text_only_meta",
            )
        )
        return calls

    if "/v1/chat/completions" not in api_url:
        cc_url = api_url.rstrip("/") + "/v1/chat/completions"
        calls.append(
            (
                cc_url,
                payloads["chat_completions.input_audio"],
                "chat_completions.input_audio",
            )
        )
        calls.append(
            (
                cc_url,
                payloads["chat_completions.text_only_meta"],
                "chat_completions.text_only_meta",
            )
        )
    else:
        calls.append(
            (
                api_url,
                payloads["chat_completions.text_only_meta"],
                "chat_completions.text_only_meta",
            )
        )
    return calls


def _execute_ab_judge_candidate_call(
    *,
    call_url: str,
    payload: dict[str, Any],
    call_tag: str,
    headers: dict[str, str],
    timeout: int,
    started: float,
    model_name: str,
) -> dict[str, Any]:
    """执行一次 A/B 候选调用并解析结果；HTTPError 交由上层决定是否重试下一个形态。"""
    response_text = ""
    content = ""
    try:
        req = urllib.request.Request(
            call_url,
            data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            response_text = resp.read().decode("utf-8", errors="replace")

        content = extract_llm_message_content(response_text)
        logger.info(
            "ab_judge_raw_response shape=%s url=%s model=%s raw_content=%s",
            call_tag,
            call_url,
            model_name,
            _response_full_for_log(content, response_text),
        )

        parsed = parse_llm_json_object(content)
        return _build_ab_judge_output(
            parsed=parsed,
            started=started,
            model_name=model_name,
            call_url=call_url,
            call_tag=call_tag,
        )
    except urllib.error.HTTPError as exc:
        body = ""
        try:
            body = exc.read().decode("utf-8", errors="replace")
        except Exception:
            body = ""
        logger.warning(
            "ab_judge_http_error_detail shape=%s url=%s model=%s status=%s body=%s",
            call_tag,
            call_url,
            model_name,
            getattr(exc, "code", "unknown"),
            _response_full_for_log("", body),
        )
        raise
    except urllib.error.URLError as exc:
        logger.warning(
            "ab_judge_url_error_detail shape=%s url=%s model=%s error=%s",
            call_tag,
            call_url,
            model_name,
            str(exc),
        )
        raise RuntimeError(f"ab_judge_network_error:{exc}") from exc
    except ValueError as exc:
        logger.warning(
            "ab_judge_parse_error_detail shape=%s url=%s model=%s error=%s raw_content=%s",
            call_tag,
            call_url,
            model_name,
            str(exc),
            _response_full_for_log(content, response_text),
        )
        preview = _response_preview("", response_text, max_len=280)
        raise RuntimeError(f"ab_judge_parse_failed:{exc};preview={preview}") from exc
    except Exception as exc:
        logger.exception(
            "ab_judge_exception_detail shape=%s url=%s model=%s raw_content=%s",
            call_tag,
            call_url,
            model_name,
            _response_full_for_log(content, response_text),
        )
        raise RuntimeError(f"ab_judge_exception:{exc}") from exc


def _build_llm_parse_prompt_body(model_name: str, prompt: str) -> dict[str, Any]:
    """构建 llm_parse_prompt 的请求体。"""
    return {
        "model": model_name,
        "messages": [
            {
                "role": "system",
                "content": (
                    "Map prompt to one style_id: natural_chat, clear_bright,"
                    " warm_close, radio_host. Return JSON with style_id, confidence"
                    " and reason only."
                ),
            },
            {"role": "user", "content": f"Prompt: {prompt}"},
        ],
            "temperature": 0.2,
                "max_tokens": 10240,
    }


def _build_llm_parse_prompt_success(
    *,
    parsed: dict[str, Any],
    style_target_center_db: dict[str, float],
    started: float,
) -> dict[str, Any]:
    """构建 llm_parse_prompt 成功返回。"""
    style_id = str(parsed.get("style_id") or "natural_chat").strip()
    if style_id not in style_target_center_db:
        style_id = "natural_chat"
    return {
        "style_id": style_id,
        "confidence": float(parsed.get("confidence") or 0.0),
        "reason": str(parsed.get("reason") or "llm_parsed"),
        "matched": [],
        "scores": {},
        "llm_trace": [
            {
                "attempted": True,
                "source": "llm",
                "reason": "llm_success",
                "elapsed_ms": _elapsed_ms(started),
            }
        ],
    }


def _build_llm_parse_prompt_fallback(
    *,
    prompt: str,
    style_fallback_fn,
    reason: str,
    trace_reason: str,
    started: float,
    error: str | None = None,
) -> dict[str, Any]:
    """构建 llm_parse_prompt 回退返回。"""
    out = style_fallback_fn(prompt)
    out["reason"] = reason
    out["llm_trace"] = [
        {
            "attempted": True,
            "source": "keyword_fallback",
            "reason": trace_reason,
            "elapsed_ms": _elapsed_ms(started),
            **({"error": error} if error is not None else {}),
        }
    ]
    return out


def _build_llm_step_prompts(
    *,
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    style_id: str,
    history: list[dict[str, Any]],
    agent_tools: dict[str, dict[str, Any]],
) -> tuple[str, str]:
    """构造 llm_step_agent_profile 所需的 system/user prompt。"""
    recent = history[-3:] if len(history) > 3 else history
    history_summary = []
    for item in recent:
        history_summary.append(
            {
                "step": item.get("step"),
                "error_db": item.get("evaluation", {}).get("error_db"),
                "fit": item.get("evaluation", {}).get("fit"),
                "gain_db": item.get("profile", {}).get("gain_db"),
                "compressor_ratio": item.get("profile", {}).get("compressor_ratio"),
            }
        )

    bands_info = {}
    raw_bands = features.get("bands", {})
    if isinstance(raw_bands, dict):
        for key, value in raw_bands.items():
            if value is not None and isinstance(value, (int, float)):
                bands_info[key] = round(float(value), 1)

    tools_desc = "\n".join(
        (
            f'- {name}: {info["description"]}  参数: '
            f'{json.dumps(info["params"], ensure_ascii=False)}'
        )
        for name, info in agent_tools.items()
    )
    system_prompt = (
        "你是一位专业音频调音师 AI Agent（多工具 ReAct 模式）。\n"
        "根据当前音频特征，从以下工具中选择 **一个** 执行：\n\n"
        f"{tools_desc}\n\n"
        "【重要输出规则】\n"
        "- 直接输出 JSON，不要在 JSON 前后添加任何说明文字\n"
        "- thought 字段写在 JSON 内部，简洁（50字内）\n"
        "- 不要使用 markdown 代码块、不要换行包裹\n\n"
        "输出格式（只输出这一行 JSON）：\n"
        '{"thought": "简短推理", "tool": "工具名", "args": {参数键值对}}'
    )

    user_content = (
        f"目标风格: {style_id}\n"
        f"目标响度: {target_center_db} dBFS\n\n"
        f"当前音频特征:\n"
        f"  avg_rms_db: {features.get('avg_rms_db')}\n"
        f"  peak_db: {features.get('peak_db')}\n"
        f"  dynamic_span_db: {features.get('dynamic_span_db')}\n"
        f"  频段能量: {json.dumps(bands_info, ensure_ascii=False)}\n\n"
        f"当前 profile:\n"
        f"  {json.dumps(profile, ensure_ascii=False)}\n\n"
        f"历史记录（最近几步）:\n"
        f"  {json.dumps(history_summary, ensure_ascii=False)}\n\n"
        f"请分析当前状态，给出下一步调参方案。"
    )
    return system_prompt, user_content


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
    """执行带指数退避的 JSON POST，返回响应文本。"""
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


def _parse_llm_step_decision(content: str) -> dict[str, Any]:
    """解析 llm_step 响应文本，输出 thought/tool/args 与 parse_reason。"""
    parsed: dict[str, Any] | None = None
    parse_reason = "json"
    try:
        parsed = parse_llm_json_object(content)
    except Exception:
        parsed = parse_llm_profile_from_text(content)
        parse_reason = "kv_fallback"

    if not isinstance(parsed, dict):
        raise ValueError("llm_content_not_json_object")

    thought = _sanitize_thought_short(
        str(parsed.get("thought") or "LLM 未返回推理过程"),
        max_len=120,
    )

    tool_name = str(parsed.get("tool") or "").strip()
    tool_args = parsed.get("args") or {}
    if not isinstance(tool_args, dict):
        tool_args = {}

    if not tool_name:
        legacy_keys = {
            "gain_db",
            "compressor_ratio",
            "compressor_threshold_db",
            "eq_low_db",
            "eq_presence_db",
        }
        if any(key in parsed for key in legacy_keys):
            tool_name = "adjust_all"
            tool_args = {key: parsed.get(key) for key in legacy_keys if key in parsed}

    return {
        "parse_reason": parse_reason,
        "thought": thought,
        "tool_name": tool_name,
        "tool_args": tool_args,
    }


def _sanitize_llm_tool_decision(
    tool_name: str,
    tool_args: dict[str, Any],
) -> tuple[str, bool, dict[str, Any], bool]:
    """对 LLM 返回的工具名与参数做白名单归一与过滤。"""
    from .tools import sanitize_tool_name, sanitize_tool_args

    resolved_tool_name, tool_valid = sanitize_tool_name(tool_name)
    sanitized_tool_args, has_invalid_arg = sanitize_tool_args(
        resolved_tool_name,
        tool_args,
    )
    return resolved_tool_name, tool_valid, sanitized_tool_args, has_invalid_arg


def _ab_judge_system_prompt() -> str:
    # 系统提示：用于告知 LLM 输出结构化 A/B 判定的约束
    return (
        "你是专业音频评测专家。你会收到用户目标 prompt、before 音频、after 音频。"
        "请严格比较哪个更符合目标，不允许输出 markdown。"
        "必须只返回 JSON 对象，字段为："
        '{"winner":"before|after|tie","confidence":0~1,"reason":"简短中文说明","scores":{"before":0~1,"after":0~1}}。'
    )


def _ab_judge_user_prompt(prompt: str) -> str:
    # 简短的用户提示模板（优先将音频以多媒体方式发送给模型）
    return f"用户目标：{prompt}\n请比较 before 与 after 两段音频，返回严格 JSON。"


def _ab_judge_user_prompt_text_fallback(
    prompt: str, before_meta: dict[str, Any], after_meta: dict[str, Any]
) -> str:
    return (
        f"用户目标：{prompt}\n"
        "以下是两段音频的客观特征摘要，请据此判断谁更符合目标。\n"
        f"before={json.dumps(before_meta, ensure_ascii=False)}\n"
        f"after={json.dumps(after_meta, ensure_ascii=False)}\n"
        "请只返回 JSON："
        '{"winner":"before|after|tie","confidence":0~1,"reason":"简短中文说明","scores":{"before":0~1,"after":0~1}}'
    )


def _safe_audio_meta_from_base64(audio_b64: str) -> dict[str, Any]:
    """从 base64 编码的 WAV 数据中读取基本客观特征（rms/peak/duration）。

    对异常场景做容错，解析失败返回字段为 None 的占位字典。
    """
    try:
        import base64
        import io
        import wave
        import audioop

        raw = base64.b64decode(audio_b64.encode("ascii"), validate=False)
        with wave.open(io.BytesIO(raw), "rb") as wf:
            n_channels = wf.getnchannels()
            sampwidth = wf.getsampwidth()
            fr = wf.getframerate()
            nframes = wf.getnframes()
            pcm = wf.readframes(nframes)

        if n_channels > 1:
            pcm = audioop.tomono(pcm, sampwidth, 0.5, 0.5)

        rms = audioop.rms(pcm, sampwidth)
        peak = audioop.max(pcm, sampwidth)
        max_val = float((1 << (8 * sampwidth - 1)) - 1)
        rms_db = 20.0 * (
            0.0 if rms <= 0 else __import__("math").log10(max(rms / max_val, 1e-12))
        )
        peak_db = 20.0 * (
            0.0 if peak <= 0 else __import__("math").log10(max(peak / max_val, 1e-12))
        )

        duration_s = float(nframes) / float(fr) if fr > 0 else 0.0
        return {
            "duration_s": round(duration_s, 3),
            "samplerate": int(fr),
            "rms_dbfs": round(float(rms_db), 3),
            "peak_dbfs": round(float(peak_db), 3),
        }
    except Exception:
        return {
            "duration_s": None,
            "samplerate": None,
            "rms_dbfs": None,
            "peak_dbfs": None,
        }


def llm_ab_judge_audio_pair(
    *,
    prompt: str,
    before_audio_base64: str,
    after_audio_base64: str,
    mime_type: str = "audio/wav",
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """调用外部 LLM（或本地 model service）对比两段音频，返回结构化判定结果。

    本函数会尝试多种调用形态（messages+audio_url / input_audio / text-only fallback），
    并对常见的 HTTP/解析错误做容错回退或最终抛出明确异常。
    返回 dict：包含 `winner`/`confidence`/`scores`/`reason` 等字段。
    """
    maybe_load_env_file()
    model_name = (
        os.environ.get("AB_JUDGE_MODEL")
        or os.environ.get("LLM_MODEL")
        or "Gemini-2.5-pro"
    )
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("AB_JUDGE_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "AB_JUDGE_API_URL", "https://modelservice.jdcloud.com/v1/messages"
    )
    timeout = int(os.environ.get("AB_JUDGE_TIMEOUT", "120"))

    if not api_key:
        raise RuntimeError("ab_judge_missing_api_key")
    if not str(prompt or "").strip():
        raise ValueError("ab_judge_empty_prompt")
    if (
        not str(before_audio_base64 or "").strip()
        or not str(after_audio_base64 or "").strip()
    ):
        raise ValueError("ab_judge_empty_audio")

    started = time.perf_counter()
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}
    user_prompt = _ab_judge_user_prompt(prompt)

    before_meta = _safe_audio_meta_from_base64(before_audio_base64)
    after_meta = _safe_audio_meta_from_base64(after_audio_base64)
    user_prompt_text_fallback = _ab_judge_user_prompt_text_fallback(
        prompt, before_meta, after_meta
    )

    payloads = _build_ab_judge_payloads(
        model_name=model_name,
        user_prompt=user_prompt,
        user_prompt_text_fallback=user_prompt_text_fallback,
        before_audio_base64=before_audio_base64,
        after_audio_base64=after_audio_base64,
        mime_type=mime_type,
    )
    candidate_calls = _build_ab_judge_candidate_calls(api_url, payloads)

    last_http_err: str | None = None
    for call_url, payload, call_tag in candidate_calls:
        try:
            return _execute_ab_judge_candidate_call(
                call_url=call_url,
                payload=payload,
                call_tag=call_tag,
                headers=headers,
                timeout=timeout,
                started=started,
                model_name=model_name,
            )
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")
            except Exception:
                body = ""
            if "<html" in body.lower():
                pre_json = _extract_json_from_html_pre(body)
                if pre_json:
                    body = pre_json
            preview = re.sub(r"\s+", " ", body).strip()[:280] if body else ""
            logger.warning(
                "ab_judge_attempt_failed_http shape=%s url=%s model=%s status=%s body_full=%s",
                call_tag,
                call_url,
                model_name,
                getattr(exc, "code", "unknown"),
                _response_full_for_log("", body),
            )
            last_http_err = f"{exc};shape={call_tag};url={call_url};model={model_name};body={preview}"
            continue
        except RuntimeError as exc:
            msg = str(exc)
            if msg.startswith("ab_judge_parse_failed:"):
                logger.warning(
                    "ab_judge_attempt_failed_parse shape=%s url=%s model=%s error=%s",
                    call_tag,
                    call_url,
                    model_name,
                    msg,
                )
                try:
                    preview = msg.split(";preview=", 1)[1]
                except Exception:
                    preview = ""
                last_http_err = f"parse_failed;shape={call_tag};url={call_url};model={model_name};preview={preview}"
                continue
            logger.warning(
                "ab_judge_attempt_failed_runtime shape=%s url=%s model=%s error=%s",
                call_tag,
                call_url,
                model_name,
                msg,
            )
            raise

    msg = f"ab_judge_http_error:{last_http_err or 'unknown_http_error'}"
    if last_http_err and str(last_http_err).startswith("parse_failed"):
        raise RuntimeError(f"ab_judge_parse_failed:{last_http_err}")

    raise AbJudgeError(msg, code="ab_judge_http_error", preview=(last_http_err or None))


def llm_parse_prompt(
    prompt: str,
    *,
    style_target_center_db: dict[str, float],
    style_fallback_fn,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """请求 LLM 将用户 prompt 映射为内部 `style_id`。

    若未提供 API Key，使用 `style_fallback_fn` 作为回退输出。
    返回包含 `style_id`、`confidence`、`reason`、`llm_trace` 的字典。
    """

    maybe_load_env_file()
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    if api_key_override is not None:
        api_key = str(api_key_override).strip()
    else:
        api_key = os.environ.get("OPENAI_API_KEY") or os.environ.get("LLM_API_KEY")
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )
    if not api_key or not str(prompt or "").strip():
        out = style_fallback_fn(prompt)
        out["reason"] = "missing_api_key_or_empty_prompt"
        out["llm_trace"][0]["reason"] = "missing_api_key_or_empty_prompt"
        return out

    started = time.perf_counter()
    body = _build_llm_parse_prompt_body(model_name, prompt)
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}

    try:
        req = urllib.request.Request(
            api_url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            response_text = resp.read().decode("utf-8", errors="replace")
        content = extract_llm_message_content(response_text)
        parsed = parse_llm_json_object(content)
        return _build_llm_parse_prompt_success(
            parsed=parsed,
            style_target_center_db=style_target_center_db,
            started=started,
        )
    except urllib.error.HTTPError as exc:
        return _build_llm_parse_prompt_fallback(
            prompt=prompt,
            style_fallback_fn=style_fallback_fn,
            reason="llm_http_error_fallback",
            trace_reason="llm_http_error",
            started=started,
            error=str(exc),
        )
    except Exception as exc:
        return _build_llm_parse_prompt_fallback(
            prompt=prompt,
            style_fallback_fn=style_fallback_fn,
            reason="llm_exception_fallback",
            trace_reason="llm_exception",
            started=started,
            error=str(exc),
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
    api_key_override: str | None = None,
) -> dict[str, Any]:
    """使用 LLM 决策下一步 profile 调整或回退到数值策略。

    主要流程：构造 system/user prompt -> 调用 LLM -> 解析 JSON 或 KV 回退 ->
    验证工具名与参数 -> 若合法则执行工具函数并返回新的 profile。
    在缺少 API key、解析失败或工具不合法时，会回退到 `numeric_step_fn` 返回值。
    """

    maybe_load_env_file()
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL", "https://api.openai.com/v1/chat/completions"
    )
    timeout = int(os.environ.get("LLM_TIMEOUT", "120"))
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.2"))

    if not api_key:
        return {
            "next_profile": numeric_step_fn(profile, features, target_center_db),
            "thought": "无 API Key，使用数值公式调参。",
            "llm_used": False,
            "elapsed_ms": 0.0,
            "error_code": "llm_missing_api_key",
        }

    system_prompt, user_content = _build_llm_step_prompts(
        profile=profile,
        features=features,
        target_center_db=target_center_db,
        style_id=style_id,
        history=history,
        agent_tools=agent_tools,
    )

    max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "10240"))
    body = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {"Content-Type": "application/json", "Authorization": f"Bearer {api_key}"}

    started = time.perf_counter()
    response_text = ""
    content = ""
    max_retries = int(os.environ.get("LLM_MAX_RETRIES", "3"))
    backoff_base = float(os.environ.get("LLM_RETRY_BACKOFF_BASE", "0.8"))
    max_backoff = float(os.environ.get("LLM_RETRY_MAX_BACKOFF", "10.0"))
    try:
        response_text = _post_json_with_retry(
            api_url=api_url,
            body=body,
            headers=headers,
            timeout=timeout,
            max_retries=max_retries,
            backoff_base=backoff_base,
            max_backoff=max_backoff,
        )

        content = extract_llm_message_content(response_text)

        decision = _parse_llm_step_decision(content)
        parse_reason = str(decision["parse_reason"])
        thought = str(decision["thought"])
        tool_name = str(decision["tool_name"])
        tool_args = decision["tool_args"]
        if not isinstance(tool_args, dict):
            tool_args = {}

        resolved_tool_name, tool_valid, sanitized_tool_args, has_invalid_arg = (
            _sanitize_llm_tool_decision(tool_name, tool_args)
        )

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
            elapsed_ms = _elapsed_ms(started)
            return {
                "next_profile": profile,
                "thought": thought,
                "tool_name": "finish",
                "tool_args": sanitized_tool_args,
                "llm_used": True,
                "elapsed_ms": elapsed_ms,
                "parse_reason": parse_reason,
            }

        next_profile = execute_tool_fn(resolved_tool_name, sanitized_tool_args, profile)
        elapsed_ms = _elapsed_ms(started)
        out = {
            "next_profile": next_profile,
            "thought": thought,
            "tool_name": resolved_tool_name,
            "tool_args": sanitized_tool_args,
            "llm_used": True,
            "elapsed_ms": elapsed_ms,
            "parse_reason": parse_reason,
        }
        if has_invalid_arg:
            out["error_code"] = "llm_invalid_tool_args"
        return out
    except urllib.error.HTTPError as exc:
        preview = _response_preview(content, response_text, max_len=280)
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM HTTP异常（{exc}），回退到数值公式。 原始返回预览：{preview}",
            started=started,
            error_code="llm_http_error",
        )
    except ValueError as exc:
        preview = _response_preview(content, response_text, max_len=280)
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM 解析失败（{exc}），回退到数值公式。 原始返回预览：{preview}",
            started=started,
            error_code="llm_parse_failed",
        )
    except Exception as exc:
        preview = _response_preview(content, response_text, max_len=280)
        return _numeric_fallback_result(
            profile=profile,
            features=features,
            target_center_db=target_center_db,
            numeric_step_fn=numeric_step_fn,
            thought=f"LLM 调用异常（{exc}），回退到数值公式。 原始返回预览：{preview}",
            started=started,
            error_code="llm_exception",
        )
