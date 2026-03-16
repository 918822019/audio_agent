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
    """自定义异常：A/B 判定调用最终失败时抛出。"""

    def __init__(
        self, message: str, *, code: str | None = None, preview: str | None = None
    ):
        super().__init__(message)
        self.code = code
        self.preview = preview


logger = logging.getLogger("audio_agent.api.tune.llm_adapter")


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


def _extract_json_from_html_pre(text: str) -> str | None:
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
            if isinstance(content, dict):
                text_part = content.get("text")
                if isinstance(text_part, str) and text_part.strip():
                    return text_part
        maybe_text = first.get("text") if isinstance(first, dict) else None
        if isinstance(maybe_text, str) and maybe_text.strip():
            return maybe_text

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


def _clamp_01(value: Any, default: float = 0.0) -> float:
    try:
        v = float(value)
    except Exception:
        v = float(default)
    return max(0.0, min(1.0, v))


def _response_preview(content: str, response_text: str, max_len: int = 280) -> str:
    preview_source = content if str(content or "").strip() else response_text
    return re.sub(r"\s+", " ", str(preview_source or "")).strip()[:max_len] or "<empty>"


def _response_full_for_log(content: str, response_text: str, max_len: int = 50000) -> str:
    source = content if str(content or "").strip() else response_text
    normalized = re.sub(r"\r\n?", "\n", str(source or ""))
    if len(normalized) <= max_len:
        return normalized
    return normalized[:max_len] + "\n...[truncated]"


def _build_ab_judge_output(
    *,
    parsed: dict[str, Any],
    started: float,
    model_name: str,
    call_url: str,
    call_tag: str,
) -> dict[str, Any]:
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


def _ab_judge_system_prompt() -> str:
    return (
        "你是专业音频评测专家。你会收到用户目标 prompt、before 音频、after 音频。"
        "请严格比较哪个更符合目标，不允许输出 markdown。"
        "必须只返回 JSON 对象，字段为："
        '{"winner":"before|after|tie","confidence":0~1,"reason":"简短中文说明","scores":{"before":0~1,"after":0~1}}。'
    )


def _ab_judge_user_prompt(prompt: str) -> str:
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
    try:
        import base64
        import io
        import wave
        import audioop
        import math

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
        rms_db = 20.0 * (0.0 if rms <= 0 else math.log10(max(rms / max_val, 1e-12)))
        peak_db = 20.0 * (0.0 if peak <= 0 else math.log10(max(peak / max_val, 1e-12)))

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


def _build_ab_judge_payloads(
    *,
    model_name: str,
    user_prompt: str,
    user_prompt_text_fallback: str,
    before_audio_base64: str,
    after_audio_base64: str,
    mime_type: str,
) -> dict[str, dict[str, Any]]:
    system_prompt = _ab_judge_system_prompt()
    audio_format = mime_type.split("/")[-1]

    chat_audio_url = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {"type": "audio_url", "audio_url": {"url": f"data:{mime_type};base64,{before_audio_base64}"}},
                    {"type": "audio_url", "audio_url": {"url": f"data:{mime_type};base64,{after_audio_base64}"}},
                ],
            },
        ],
        "temperature": 0.2,
        "max_tokens": 10240,
    }

    messages_audio_url = dict(chat_audio_url)
    messages_input_audio = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt},
                    {"type": "input_audio", "input_audio": {"data": before_audio_base64, "format": audio_format}},
                    {"type": "input_audio", "input_audio": {"data": after_audio_base64, "format": audio_format}},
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
        "chat.audio_url": chat_audio_url,
        "messages.audio_url": messages_audio_url,
        "messages.input_audio": messages_input_audio,
        "messages.text_only_meta": text_only,
    }


def _build_ab_judge_candidate_calls(
    api_url: str,
    payloads: dict[str, dict[str, Any]],
) -> list[tuple[str, dict[str, Any], str]]:
    calls: list[tuple[str, dict[str, Any], str]] = []
    if "/v1/messages" in api_url:
        cc_url = api_url.replace("/v1/messages", "/v1/chat/completions")
        calls.append((cc_url, payloads["chat.audio_url"], "chat.audio_url"))
        calls.append((api_url, payloads["messages.audio_url"], "messages.audio_url"))
    elif "/v1/chat/completions" in api_url:
        msg_url = api_url.replace("/v1/chat/completions", "/v1/messages")
        calls.append((api_url, payloads["chat.audio_url"], "chat.audio_url"))
        calls.append((msg_url, payloads["messages.audio_url"], "messages.audio_url"))
    else:
        calls.append((api_url, payloads["chat.audio_url"], "chat.audio_url"))

    msg_like_url = (
        api_url if "/v1/messages" in api_url else api_url.replace("/v1/chat/completions", "/v1/messages")
    )
    calls.append((msg_like_url, payloads["messages.input_audio"], "messages.input_audio"))
    calls.append((msg_like_url, payloads["messages.text_only_meta"], "messages.text_only_meta"))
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
    response_text = ""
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
    except urllib.error.HTTPError:
        raise
    except urllib.error.URLError as exc:
        raise RuntimeError(f"ab_judge_network_error:{exc}") from exc
    except ValueError as exc:
        preview = _response_preview("", response_text, max_len=280)
        raise RuntimeError(f"ab_judge_parse_failed:{exc};preview={preview}") from exc
    except Exception as exc:
        raise RuntimeError(f"ab_judge_exception:{exc}") from exc


def llm_ab_judge_audio_pair(
    *,
    prompt: str,
    before_audio_base64: str,
    after_audio_base64: str,
    mime_type: str = "audio/wav",
    api_key_override: str | None = None,
) -> dict[str, Any]:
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
    api_url = os.environ.get("AB_JUDGE_API_URL", "https://modelservice.jdcloud.com/v1/messages")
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
            code = int(getattr(exc, "code", 0) or 0)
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
                code,
                _response_full_for_log("", body),
            )
            prefix = "ab_judge_gateway_error" if code in {502, 503, 504} else "ab_judge_http_error"
            last_http_err = (
                f"{prefix}:status={code};shape={call_tag};url={call_url};model={model_name};body={preview}"
            )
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
                last_http_err = f"ab_judge_parse_failed:shape={call_tag};url={call_url};model={model_name};preview={preview}"
                continue
            logger.warning(
                "ab_judge_attempt_failed_runtime shape=%s url=%s model=%s error=%s",
                call_tag,
                call_url,
                model_name,
                msg,
            )
            raise

    if last_http_err:
        if last_http_err.startswith("ab_judge_parse_failed:"):
            raise RuntimeError(last_http_err)
        if last_http_err.startswith("ab_judge_gateway_error:"):
            raise RuntimeError(last_http_err)
        raise AbJudgeError(last_http_err, code="ab_judge_http_error", preview=last_http_err)

    raise AbJudgeError("ab_judge_http_error:unknown_http_error", code="ab_judge_http_error")
