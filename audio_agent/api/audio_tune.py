from fastapi import APIRouter, UploadFile, File, Form
from audio_agent.analysis import fft, dynamics
from typing import Any, Callable, cast
import numpy as np
import time
import json
import re
import urllib.request
import urllib.error
import logging
import random
import socket
import uuid

try:
    from audio_agent.decision.engine import tune_audio as _imported_tune_audio

    tune_audio_fn: Callable[[np.ndarray, int], np.ndarray] | None = _imported_tune_audio
except Exception:
    from audio_agent.decision import engine

    tune_audio_fn = cast(
        Callable[[np.ndarray, int], np.ndarray] | None,
        getattr(engine, "tune_audio", None),
    )
import tempfile
import os
from pathlib import Path

try:
    from audio_agent.api import events as api_events
except Exception:
    api_events = None  # type: ignore[assignment]

try:
    import soundfile as sf  # type: ignore[import-untyped]
except Exception:
    sf = None

from scipy.io import wavfile  # type: ignore[import-untyped]
import base64

router = APIRouter()
logger = logging.getLogger("audio_agent.api.audio_tune")

_STYLE_TARGET_CENTER_DB = {
    "natural_chat": -47.0,
    "clear_bright": -44.0,
    "warm_close": -40.0,
    "radio_host": -42.0,
}

_STYLE_PROMPT_HINTS: dict[str, dict[str, Any]] = {
    "natural_chat": {
        "keywords": ["自然", "聊天", "轻松", "casual", "natural"],
        "weight": 1.0,
    },
    "clear_bright": {
        "keywords": ["清晰", "通透", "明亮", "clear", "bright"],
        "weight": 1.15,
    },
    "warm_close": {
        "keywords": [
            "温暖",
            "厚",
            "贴耳",
            "御姐",
            "御姐音",
            "磁性",
            "低沉",
            "warm",
            "close",
            "deep",
        ],
        "weight": 1.15,
    },
    "radio_host": {
        "keywords": [
            "电台",
            "主持",
            "播报",
            "主播",
            "radio",
            "host",
            "broadcast",
        ],
        "weight": 1.2,
    },
}


def _emit_tune_event(
    *,
    event_type: str,
    request_id: str,
    trace_id: str,
    payload: dict[str, Any],
    source: str = "api.audio_tune",
) -> None:
    if api_events is None:
        return
    try:
        api_events.notify(
            {
                "event_type": event_type,
                "request_id": request_id,
                "trace_id": trace_id,
                "source": source,
                "payload": payload,
            }
        )
    except Exception:
        pass


def _err(code: str, message: str, *, request_id: str | None = None, trace_id: str | None = None, **extra: Any) -> dict:
    body: dict[str, Any] = {
        "ok": False,
        "error": {"code": str(code), "message": str(message)},
    }
    if request_id is not None:
        body["request_id"] = str(request_id)
    if trace_id is not None:
        body["trace_id"] = str(trace_id)
    if extra:
        body.update(extra)
    return body


def _maybe_load_env_file() -> None:
    if os.environ.get("LLM_API_KEY") or os.environ.get("OPENAI_API_KEY"):
        return
    try:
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


def _parse_bool_form(value: Any, default: bool = True) -> bool:
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in {"1", "true", "yes", "on"}:
        return True
    if text in {"0", "false", "no", "off"}:
        return False
    return default


def _extract_first_json_object(text: str) -> str | None:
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


def _extract_last_json_object(text: str) -> str | None:
    depth = 0
    end = -1
    in_string = False
    escaped = False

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


def _parse_llm_json_object(content: str) -> dict[str, Any]:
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

        extracted = _extract_first_json_object(candidate)
        if not extracted:
            extracted = _extract_last_json_object(candidate)
        if not extracted:
            continue
        try:
            parsed = json.loads(extracted)
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            continue

    raise ValueError("llm_content_not_json_object")


def _parse_llm_profile_from_text(content: str) -> dict[str, Any] | None:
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


def _extract_llm_message_content(response_text: str) -> str:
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


def _style_from_prompt(prompt: str) -> dict[str, Any]:
    text = str(prompt or "").strip().lower()
    if not text:
        return {
            "style_id": "natural_chat",
            "confidence": 0.0,
            "reason": "empty_prompt_fallback",
            "matched": [],
            "scores": {key: 0.0 for key in _STYLE_PROMPT_HINTS.keys()},
            "llm_trace": [
                {
                    "attempted": False,
                    "source": "keyword_fallback",
                    "reason": "empty_prompt_fallback",
                    "elapsed_ms": 0.0,
                }
            ],
        }

    scores = {key: 0.0 for key in _STYLE_PROMPT_HINTS.keys()}
    matched = []
    for style_id, meta in _STYLE_PROMPT_HINTS.items():
        weight = float(meta.get("weight", 1.0))
        for keyword in meta.get("keywords", []):
            if keyword and keyword in text:
                scores[style_id] += weight
                matched.append({"style_id": style_id, "keyword": keyword})

    best_style = max(scores, key=lambda item: scores[item])
    top = float(scores.get(best_style, 0.0))
    sorted_scores = sorted(scores.values(), reverse=True)
    second = float(sorted_scores[1]) if len(sorted_scores) > 1 else 0.0
    confidence = min(1.0, (top - second + 1.0) / (top + 1.0)) if top > 0 else 0.0
    reason = "keyword_match"
    if top <= 0:
        best_style = "natural_chat"
        reason = "no_keyword_fallback"

    return {
        "style_id": best_style,
        "confidence": round(confidence, 3),
        "reason": reason,
        "matched": matched,
        "scores": scores,
        "llm_trace": [
            {
                "attempted": False,
                "source": "keyword_fallback",
                "reason": reason,
                "elapsed_ms": 0.0,
            }
        ],
    }


def _llm_parse_prompt(
    prompt: str,
    api_key_override: str | None = None,
) -> dict[str, Any]:
    _maybe_load_env_file()
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL",
        "https://api.openai.com/v1/chat/completions",
    )
    if not api_key or not str(prompt or "").strip():
        out = _style_from_prompt(prompt)
        out["reason"] = "missing_api_key_or_empty_prompt"
        out["llm_trace"][0]["reason"] = "missing_api_key_or_empty_prompt"
        return out

    started = time.perf_counter()
    body = {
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
        "max_tokens": 120,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    try:
        req = urllib.request.Request(
            api_url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            response_text = resp.read().decode("utf-8", errors="replace")
        content = _extract_llm_message_content(response_text)
        parsed = _parse_llm_json_object(content)
        style_id = str(parsed.get("style_id") or "natural_chat").strip()
        if style_id not in _STYLE_TARGET_CENTER_DB:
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
                    "elapsed_ms": round(
                        (time.perf_counter() - started) * 1000.0,
                        2,
                    ),
                }
            ],
        }
    except Exception as exc:
        out = _style_from_prompt(prompt)
        out["reason"] = "llm_exception_fallback"
        out["llm_trace"] = [
            {
                "attempted": True,
                "source": "keyword_fallback",
                "reason": "llm_exception",
                "error": str(exc),
                "elapsed_ms": round((time.perf_counter() - started) * 1000.0, 2),
            }
        ]
        return out


def _safe_float(value: Any) -> float | None:
    try:
        val = float(value)
    except Exception:
        return None
    if not np.isfinite(val):
        return None
    return val


def _default_agent_profile() -> dict[str, float]:
    return {
        "gain_db": 0.0,
        "compressor_ratio": 2.0,
        "compressor_threshold_db": -18.0,
        "eq_low_db": 0.0,
        "eq_presence_db": 0.0,
    }


def _normalize_agent_profile(profile: dict[str, Any]) -> dict[str, float]:
    out = _default_agent_profile()
    out["gain_db"] = max(-30.0, min(20.0, float(profile.get("gain_db", 0.0))))
    out["compressor_ratio"] = max(
        1.0,
        min(8.0, float(profile.get("compressor_ratio", 2.0))),
    )
    out["compressor_threshold_db"] = max(
        -40.0,
        min(-4.0, float(profile.get("compressor_threshold_db", -18.0))),
    )
    out["eq_low_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_low_db", 0.0))),
    )
    out["eq_presence_db"] = max(
        -6.0,
        min(6.0, float(profile.get("eq_presence_db", 0.0))),
    )
    return out


def _apply_soft_compressor(
    audio: np.ndarray,
    ratio: float,
    threshold_db: float,
) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float64)
    ratio = max(1.0, float(ratio))
    threshold = float(10 ** (threshold_db / 20.0))
    abs_arr = np.abs(arr)
    over = abs_arr > threshold
    if not np.any(over):
        return arr

    sign = np.sign(arr[over])
    delta = abs_arr[over] - threshold
    compressed = threshold + (delta / ratio)
    out = arr.copy()
    out[over] = sign * compressed
    return out


def _apply_agent_profile(
    audio: np.ndarray,
    profile: dict[str, float],
) -> np.ndarray:
    arr = np.asarray(audio, dtype=np.float64)

    gain_db = float(profile.get("gain_db", 0.0))
    gain_linear = float(10 ** (gain_db / 20.0))
    out = arr * gain_linear

    comp_ratio = float(profile.get("compressor_ratio", 2.0))
    comp_threshold = float(profile.get("compressor_threshold_db", -18.0))
    out = _apply_soft_compressor(out, comp_ratio, comp_threshold)

    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 0.98:
        out = out / peak * 0.98

    return out


def _extract_audio_features(
    audio: np.ndarray,
    samplerate: int,
) -> dict[str, Any]:
    avg_rms_db = _safe_float(dynamics.rms_db(audio))
    peak_db = _safe_float(dynamics.peak_db(audio))

    bands = {}
    try:
        bands = dynamics.band_levels_db(  # type: ignore[attr-defined]
            audio,
            samplerate=samplerate,
        )
    except Exception:
        try:
            from audio_agent.analysis.metrics import band_levels_db

            bands = band_levels_db(audio, samplerate=samplerate)
        except Exception:
            bands = {}

    normalized_bands = {}
    if isinstance(bands, dict):
        for key, value in bands.items():
            normalized_bands[str(key)] = _safe_float(value)

    dynamic_span = None
    if peak_db is not None and avg_rms_db is not None:
        dynamic_span = _safe_float(float(peak_db) - float(avg_rms_db))

    return {
        "avg_rms_db": avg_rms_db,
        "peak_db": peak_db,
        "dynamic_span_db": dynamic_span,
        "bands": normalized_bands,
    }


def _evaluate_agent_step(
    features: dict[str, Any],
    target_center_db: float,
) -> dict[str, Any]:
    rms_db = features.get("avg_rms_db")
    if rms_db is None:
        return {
            "fit": "bad",
            "message": "未能提取有效响度特征",
            "error_db": None,
        }

    err = float(target_center_db) - float(rms_db)
    abs_err = abs(err)
    fit = "good" if abs_err <= 1.0 else ("warn" if abs_err <= 4.0 else "bad")
    return {
        "fit": fit,
        "message": f"当前响度偏差 {err:.2f} dB",
        "error_db": round(err, 3),
    }


def _step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
) -> dict[str, float]:
    next_profile = dict(profile)

    rms_db = features.get("avg_rms_db")
    if rms_db is not None:
        err = float(target_center_db) - float(rms_db)
        gain_step = max(-3.0, min(3.0, err * 0.8))
        next_profile["gain_db"] = float(next_profile.get("gain_db", 0.0)) + gain_step

    dynamic_span = features.get("dynamic_span_db")
    if dynamic_span is not None:
        dynamic_span = float(dynamic_span)
        if dynamic_span > 18.0:
            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) + 0.4
            )
            next_profile["compressor_threshold_db"] = (
                float(next_profile.get("compressor_threshold_db", -18.0)) - 1.0
            )
        elif dynamic_span < 8.0:
            next_profile["compressor_ratio"] = (
                float(next_profile.get("compressor_ratio", 2.0)) - 0.2
            )

    return _normalize_agent_profile(next_profile)


AGENT_TOOLS: dict[str, dict[str, Any]] = {
    "adjust_gain": {
        "description": "仅调整增益（音量）。当响度偏差为主要问题时选择。",
        "params": {"gain_db": "float [-30, 20]"},
    },
    "set_compressor": {
        "description": "调整压缩参数。当动态范围过大或过小时选择。",
        "params": {
            "compressor_ratio": "float [1, 8]",
            "compressor_threshold_db": "float [-40, -4]",
        },
    },
    "apply_eq": {
        "description": "调整均衡器。当频段能量不平衡时选择。",
        "params": {
            "eq_low_db": "float [-6, 6] 低频",
            "eq_presence_db": "float [-6, 6] 中高频",
        },
    },
    "adjust_all": {
        "description": "同时调整所有参数。需要综合调整时选择。",
        "params": {
            "gain_db": "float [-30, 20]",
            "compressor_ratio": "float [1, 8]",
            "compressor_threshold_db": "float [-40, -4]",
            "eq_low_db": "float [-6, 6]",
            "eq_presence_db": "float [-6, 6]",
        },
    },
    "finish": {
        "description": "主动判断已达目标，停止迭代。",
        "params": {"reason": "string"},
    },
}

_TOOL_PROFILE_KEYS: dict[str, list[str]] = {
    "adjust_gain": ["gain_db"],
    "set_compressor": ["compressor_ratio", "compressor_threshold_db"],
    "apply_eq": ["eq_low_db", "eq_presence_db"],
    "adjust_all": [
        "gain_db",
        "compressor_ratio",
        "compressor_threshold_db",
        "eq_low_db",
        "eq_presence_db",
    ],
    "finish": [],
}


def _execute_tool(
    tool_name: str,
    args: dict[str, Any],
    profile: dict[str, float],
) -> dict[str, float]:
    next_profile = dict(profile)
    for key in _TOOL_PROFILE_KEYS.get(tool_name, []):
        if key in args:
            try:
                next_profile[key] = float(args[key])
            except (TypeError, ValueError):
                pass
    return _normalize_agent_profile(next_profile)


def _llm_step_agent_profile(
    profile: dict[str, float],
    features: dict[str, Any],
    target_center_db: float,
    style_id: str,
    history: list[dict[str, Any]],
    api_key_override: str | None = None,
) -> dict[str, Any]:
    _maybe_load_env_file()
    model_name = os.environ.get("LLM_MODEL", "gpt-4o-mini")
    api_key = (
        str(api_key_override or "").strip()
        or os.environ.get("OPENAI_API_KEY")
        or os.environ.get("LLM_API_KEY")
    )
    api_url = os.environ.get(
        "LLM_API_URL",
        "https://api.openai.com/v1/chat/completions",
    )
    timeout = int(os.environ.get("LLM_TIMEOUT", "15"))
    temperature = float(os.environ.get("LLM_TEMPERATURE", "0.2"))

    if not api_key:
        fallback = _step_agent_profile(profile, features, target_center_db)
        return {
            "next_profile": fallback,
            "thought": "无 API Key，使用数值公式调参。",
            "llm_used": False,
            "elapsed_ms": 0.0,
        }

    recent = history[-3:] if len(history) > 3 else history
    history_summary = []
    for h in recent:
        history_summary.append(
            {
                "step": h.get("step"),
                "error_db": h.get("evaluation", {}).get("error_db"),
                "fit": h.get("evaluation", {}).get("fit"),
                "gain_db": h.get("profile", {}).get("gain_db"),
                "compressor_ratio": h.get("profile", {}).get("compressor_ratio"),
            }
        )

    bands_info = {}
    raw_bands = features.get("bands", {})
    if isinstance(raw_bands, dict):
        for k, v in raw_bands.items():
            if v is not None and np.isfinite(float(v)):
                bands_info[k] = round(float(v), 1)

    tools_desc = "\n".join(
        f'- {name}: {info["description"]}  参数: {json.dumps(info["params"], ensure_ascii=False)}'
        for name, info in AGENT_TOOLS.items()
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

    max_tokens = int(os.environ.get("LLM_MAX_TOKENS", "1500"))
    body = {
        "model": model_name,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_content},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }

    started = time.perf_counter()
    response_text = ""
    content = ""
    max_retries = int(os.environ.get("LLM_MAX_RETRIES", "3"))
    backoff_base = float(os.environ.get("LLM_RETRY_BACKOFF_BASE", "0.8"))
    max_backoff = float(os.environ.get("LLM_RETRY_MAX_BACKOFF", "10.0"))
    attempt = 0
    try:
        req = urllib.request.Request(
            api_url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        while True:
            attempt += 1
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    response_text = resp.read().decode("utf-8", errors="replace")
                break
            except urllib.error.HTTPError as he:
                code = getattr(he, "code", None)
                if code == 429 and attempt < max_retries:
                    wait = min(backoff_base * (2 ** (attempt - 1)), max_backoff)
                    wait += random.uniform(0, 0.5)
                    logger.info("llm_rate_limited attempt=%d wait=%.2f", attempt, wait)
                    time.sleep(wait)
                    continue
                raise
            except (urllib.error.URLError, socket.timeout) as neterr:
                if attempt < max_retries:
                    wait = min(backoff_base * (2 ** (attempt - 1)), max_backoff)
                    wait += random.uniform(0, 0.5)
                    logger.info(
                        "llm_network_retry attempt=%d wait=%.2f err=%s",
                        attempt,
                        wait,
                        neterr,
                    )
                    time.sleep(wait)
                    continue
                raise
        content = _extract_llm_message_content(response_text)
        parse_mode = "json"
        try:
            parsed = _parse_llm_json_object(content)
        except Exception:
            parsed = _parse_llm_profile_from_text(content)
            parse_mode = "text_heuristic"
            if not parsed:
                raise ValueError("llm_content_not_json_object")
        thought = str(parsed.get("thought") or "LLM 未返回推理过程")
        tool_name = str(parsed.get("tool") or "").strip()
        tool_args = parsed.get("args") or {}
        if not isinstance(tool_args, dict):
            tool_args = {}
        if tool_name not in AGENT_TOOLS:
            old_keys = {
                "gain_db",
                "compressor_ratio",
                "compressor_threshold_db",
                "eq_low_db",
                "eq_presence_db",
            }
            if old_keys & set(parsed.keys()):
                tool_name = "adjust_all"
                tool_args = {k: parsed[k] for k in old_keys if k in parsed}
            else:
                tool_name = "adjust_all"
                tool_args = {}
        next_profile = _execute_tool(tool_name, tool_args, profile)
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        logger.info(
            "llm_step_success tool=%s parse_mode=%s thought_len=%d elapsed_ms=%.1f",
            tool_name,
            parse_mode,
            len(thought),
            elapsed_ms,
        )
        return {
            "next_profile": next_profile,
            "thought": thought,
            "tool_name": tool_name,
            "tool_args": tool_args,
            "llm_used": True,
            "elapsed_ms": elapsed_ms,
        }
    except Exception as exc:
        elapsed_ms = round((time.perf_counter() - started) * 1000.0, 2)
        preview_source = content if str(content or "").strip() else response_text
        preview = re.sub(r"\s+", " ", str(preview_source or "")).strip()[:280]
        if not preview:
            preview = "<empty>"
        logger.warning(
            "llm_step_failed error=%s elapsed_ms=%.1f fallback=numeric llm_preview=%s",
            exc,
            elapsed_ms,
            preview,
        )
        fallback = _step_agent_profile(profile, features, target_center_db)
        return {
            "next_profile": fallback,
            "thought": (
                f"LLM 调用失败（{exc}），回退到数值公式。" f" 原始返回预览：{preview}"
            ),
            "tool_name": "numeric",
            "tool_args": {},
            "llm_used": False,
            "elapsed_ms": elapsed_ms,
        }


def _write_wav_file(path: str, audio: np.ndarray, samplerate: int) -> None:
    data = np.asarray(audio, dtype=np.float64)
    data = np.clip(data, -1.0, 1.0)

    if sf is not None:
        sf.write(path, data, samplerate)
        return

    int16_data = (data * 32767.0).astype(np.int16)
    wavfile.write(path, samplerate, int16_data)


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

    filename = file.filename or "upload.wav"
    suffix = os.path.splitext(filename)[-1]
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_in:
        tmp_in.write(file.file.read())
        tmp_in_path = tmp_in.name

    try:
        audio_data, samplerate = fft.process_audio_file(tmp_in_path)
        requested_mode = str(mode or "").strip().lower()
        resolved_mode = "agent"
        if requested_mode in {"direct"}:
            logger.warning(
                "audio_tune_mode_overridden requested=direct resolved=agent reason=endpoint_agent_only",
            )
        elif requested_mode in {"", "agent", "auto", "1", "true"}:
            resolved_mode = "agent"
        else:
            logger.warning(
                "audio_tune_unknown_mode requested=%s fallback=agent",
                requested_mode,
            )
        logger.info(
            "audio_tune_request request_id=%s trace_id=%s requested_mode=%s resolved_mode=%s file=%s samplerate=%s samples=%s",
            req_id,
            trc_id,
            requested_mode,
            resolved_mode,
            filename,
            samplerate,
            int(np.asarray(audio_data).size),
        )

        if resolved_mode == "agent":
            try:
                steps = max(1, min(12, int(max_steps)))
                step_min_ms = max(0, min(2000, int(min_step_ms)))
                prompt_text = str(prompt or "").strip()
                use_llm_flag = _parse_bool_form(use_llm, default=True)
                request_api_key = str(llm_api_key or "").strip()
                parsed = (
                    _llm_parse_prompt(
                        prompt_text,
                        api_key_override=request_api_key,
                    )
                    if (prompt_text and use_llm_flag)
                    else _style_from_prompt(prompt_text)
                )
                style_id = str(parsed.get("style_id") or "natural_chat")
                target_center = float(_STYLE_TARGET_CENTER_DB.get(style_id, -47.0))
                logger.info(
                    "audio_tune_agent_prompt request_id=%s style=%s reason=%s confidence=%s use_llm=%s prompt_len=%s prompt=%s",
                    req_id,
                    style_id,
                    parsed.get("reason"),
                    parsed.get("confidence"),
                    use_llm_flag,
                    len(prompt_text),
                    prompt_text,
                )
                profile = _default_agent_profile()
                history = []
                actions = []
                applied = np.asarray(audio_data, dtype=np.float64)
                final_features = _extract_audio_features(applied, samplerate)
                final_evaluation = _evaluate_agent_step(
                    final_features,
                    target_center,
                )
                started_at = time.perf_counter()

                _emit_tune_event(
                    event_type="upload_tune_started",
                    request_id=req_id,
                    trace_id=trc_id,
                    payload={
                        "mode": "agent",
                        "filename": filename,
                        "max_steps": steps,
                        "samplerate": int(samplerate),
                        "samples": int(np.asarray(audio_data).size),
                    },
                )

                for step in range(1, steps + 1):
                    step_started_at = time.perf_counter()
                    applied = _apply_agent_profile(audio_data, profile)
                    features = _extract_audio_features(applied, samplerate)
                    evaluation = _evaluate_agent_step(features, target_center)
                    action_name = "evaluate"
                    step_thought = ""
                    step_llm_used = False

                    history.append(
                        {
                            "step": step,
                            "profile": dict(profile),
                            "features": features,
                            "evaluation": evaluation,
                            "thought": "",
                            "llm_used": False,
                            "step_elapsed_ms": 0.0,
                        }
                    )
                    logger.info(
                        "audio_tune_agent_step request_id=%s step=%s fit=%s error_db=%s gain_db=%.2f ratio=%.2f threshold_db=%.2f",
                        req_id,
                        step,
                        evaluation.get("fit"),
                        evaluation.get("error_db"),
                        float(profile.get("gain_db", 0.0)),
                        float(profile.get("compressor_ratio", 2.0)),
                        float(profile.get("compressor_threshold_db", -18.0)),
                    )

                    final_features = features
                    final_evaluation = evaluation
                    if evaluation.get("fit") == "good":
                        action_name = "stop_fit_good"
                        step_thought = "当前拟合已达标，停止迭代。"
                        actions.append(
                            {
                                "step": step,
                                "action": action_name,
                                "reason": "fit_reached",
                            }
                        )
                        step_elapsed_ms = (
                            time.perf_counter() - step_started_at
                        ) * 1000.0
                        if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                            time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                            step_elapsed_ms = (
                                time.perf_counter() - step_started_at
                            ) * 1000.0
                        history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
                        history[-1]["thought"] = step_thought
                        _emit_tune_event(
                            event_type="upload_tune_step",
                            request_id=req_id,
                            trace_id=trc_id,
                            payload={
                                "step": step,
                                "action": action_name,
                                "fit": evaluation.get("fit"),
                                "error_db": evaluation.get("error_db"),
                                "thought": step_thought,
                                "step_elapsed_ms": round(step_elapsed_ms, 2),
                            },
                        )
                        logger.info(
                            "audio_tune_agent_stop request_id=%s reason=fit_reached step=%s error_db=%s",
                            req_id,
                            step,
                            evaluation.get("error_db"),
                        )
                        break

                    if use_llm_flag:
                        llm_result = _llm_step_agent_profile(
                            profile,
                            features,
                            target_center,
                            style_id,
                            history,
                            api_key_override=request_api_key,
                        )
                        next_profile = llm_result["next_profile"]
                        step_thought = llm_result["thought"]
                        step_llm_used = llm_result["llm_used"]
                        llm_tool_name = llm_result.get("tool_name", "adjust_all")
                        llm_tool_args = llm_result.get("tool_args", {})
                    else:
                        next_profile = _step_agent_profile(
                            profile,
                            features,
                            target_center,
                        )
                        step_thought = (
                            f"数值公式调参：error_db={evaluation.get('error_db')}"
                        )
                        llm_tool_name = "numeric"
                        llm_tool_args = {}

                    history[-1]["thought"] = step_thought
                    history[-1]["llm_used"] = step_llm_used

                    if use_llm_flag and llm_tool_name == "finish":
                        action_name = "stop_llm_finish"
                        actions.append(
                            {
                                "step": step,
                                "action": action_name,
                                "tool": llm_tool_name,
                                "reason": str(
                                    llm_tool_args.get("reason", "LLM 主动判断达标")
                                ),
                                "thought": step_thought,
                                "llm_used": step_llm_used,
                            }
                        )
                        step_elapsed_ms = (
                            time.perf_counter() - step_started_at
                        ) * 1000.0
                        if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                            time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                            step_elapsed_ms = (
                                time.perf_counter() - step_started_at
                            ) * 1000.0
                        history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
                        history[-1]["thought"] = step_thought
                        _emit_tune_event(
                            event_type="upload_tune_step",
                            request_id=req_id,
                            trace_id=trc_id,
                            payload={
                                "step": step,
                                "action": action_name,
                                "fit": evaluation.get("fit"),
                                "error_db": evaluation.get("error_db"),
                                "thought": step_thought,
                                "step_elapsed_ms": round(step_elapsed_ms, 2),
                            },
                        )
                        logger.info(
                            "audio_tune_agent_stop request_id=%s reason=llm_finish step=%s error_db=%s",
                            req_id,
                            step,
                            evaluation.get("error_db"),
                        )
                        break

                    if next_profile == profile:
                        action_name = "stop_no_profile_change"
                        error_db = evaluation.get("error_db")
                        if (
                            isinstance(error_db, (int, float))
                            and abs(float(error_db)) > 2.0
                        ):
                            action_name = "stop_profile_limit_reached"
                        actions.append(
                            {
                                "step": step,
                                "action": action_name,
                                "reason": "profile_converged",
                                "thought": step_thought,
                                "llm_used": step_llm_used,
                            }
                        )
                        step_elapsed_ms = (
                            time.perf_counter() - step_started_at
                        ) * 1000.0
                        if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                            time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                            step_elapsed_ms = (
                                time.perf_counter() - step_started_at
                            ) * 1000.0
                        history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
                        _emit_tune_event(
                            event_type="upload_tune_step",
                            request_id=req_id,
                            trace_id=trc_id,
                            payload={
                                "step": step,
                                "action": action_name,
                                "fit": evaluation.get("fit"),
                                "error_db": evaluation.get("error_db"),
                                "thought": step_thought,
                                "step_elapsed_ms": round(step_elapsed_ms, 2),
                            },
                        )
                        logger.info(
                            "audio_tune_agent_stop request_id=%s reason=%s step=%s error_db=%s",
                            req_id,
                            action_name,
                            step,
                            evaluation.get("error_db"),
                        )
                        break

                    action_name = llm_tool_name if use_llm_flag else "numeric_update"
                    actions.append(
                        {
                            "step": step,
                            "action": action_name,
                            "tool": llm_tool_name,
                            "tool_args": llm_tool_args,
                            "from": dict(profile),
                            "to": dict(next_profile),
                            "error_db": evaluation.get("error_db"),
                            "thought": step_thought,
                            "llm_used": step_llm_used,
                        }
                    )
                    profile = next_profile

                    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
                    if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                        time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                        step_elapsed_ms = (
                            time.perf_counter() - step_started_at
                        ) * 1000.0
                    history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)

                    _emit_tune_event(
                        event_type="upload_tune_step",
                        request_id=req_id,
                        trace_id=trc_id,
                        payload={
                            "step": step,
                            "action": action_name,
                            "fit": evaluation.get("fit"),
                            "error_db": evaluation.get("error_db"),
                            "thought": step_thought,
                            "llm_used": step_llm_used,
                            "step_elapsed_ms": round(step_elapsed_ms, 2),
                        },
                    )

                with tempfile.NamedTemporaryFile(
                    delete=False,
                    suffix=".wav",
                ) as tmp_out:
                    _write_wav_file(tmp_out.name, applied, samplerate)
                    tmp_out_path = tmp_out.name
                with open(tmp_out_path, "rb") as f:
                    result = f.read()
                os.remove(tmp_in_path)
                os.remove(tmp_out_path)

                tuning_profile = {
                    "gain_db": round(float(profile.get("gain_db", 0.0)), 2),
                    "eq_low_db": round(float(profile.get("eq_low_db", 0.0)), 2),
                    "eq_presence_db": round(
                        float(profile.get("eq_presence_db", 0.0)),
                        2,
                    ),
                    "compressor_ratio": round(
                        float(profile.get("compressor_ratio", 2.0)),
                        2,
                    ),
                    "compressor_threshold_db": round(
                        float(profile.get("compressor_threshold_db", -18.0)),
                        2,
                    ),
                }
                total_elapsed_ms = (time.perf_counter() - started_at) * 1000.0
                _emit_tune_event(
                    event_type="upload_tune_completed",
                    request_id=req_id,
                    trace_id=trc_id,
                    payload={
                        "steps": len(history),
                        "fit": (
                            final_evaluation.get("fit")
                            if final_evaluation
                            else None
                        ),
                        "total_elapsed_ms": round(total_elapsed_ms, 2),
                    },
                )
                logger.info(
                    "audio_tune_agent_done request_id=%s style=%s steps=%s fit=%s total_elapsed_ms=%.2f",
                    req_id,
                    style_id,
                    len(history),
                    final_evaluation.get("fit") if final_evaluation else None,
                    float(total_elapsed_ms),
                )
                return {
                    "ok": True,
                    "request_id": req_id,
                    "trace_id": trc_id,
                    "mode": "agent",
                    "style_id": style_id,
                    "target_center_db": target_center,
                    "max_steps": steps,
                    "min_step_ms": step_min_ms,
                    "total_elapsed_ms": round(total_elapsed_ms, 2),
                    "prompt": {
                        "text": prompt_text,
                        "parsed_style_id": style_id,
                        "reason": parsed.get("reason"),
                        "confidence": parsed.get("confidence"),
                        "llm_trace": parsed.get("llm_trace") or [],
                    },
                    "request": {
                        "requested_mode": requested_mode,
                        "resolved_mode": resolved_mode,
                        "use_llm": use_llm_flag,
                        "request_api_key": bool(request_api_key),
                        "prompt_empty": (len(prompt_text) == 0),
                        "prompt_len": len(prompt_text),
                    },
                    "history": history,
                    "actions": actions,
                    "tuning_profile": tuning_profile,
                    "features": final_features,
                    "evaluation": final_evaluation,
                    "audio_base64": base64.b64encode(result).decode("ascii"),
                }
            except Exception as agent_exc:
                logger.warning(
                    "audio_tune_agent_error request_id=%s fallback=direct file=%s error=%s",
                    req_id,
                    filename,
                    agent_exc,
                )
                resolved_mode = "direct"

        if resolved_mode == "direct":
            fallback_error = str(locals().get("agent_exc", "unknown"))
            if tune_audio_fn is not None:
                applied = tune_audio_fn(audio_data, samplerate)
            else:
                gain = 10 ** (3.0 / 20.0)
                applied = np.asarray(audio_data, dtype=np.float64) * gain
                peak = float(np.max(np.abs(applied))) if applied.size else 0.0
                if peak > 0:
                    applied = applied / peak * 0.98

            with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_out:
                _write_wav_file(tmp_out.name, applied, samplerate)
                tmp_out_path = tmp_out.name
            with open(tmp_out_path, "rb") as f:
                result = f.read()
            os.remove(tmp_in_path)
            os.remove(tmp_out_path)

            direct_features = _extract_audio_features(applied, samplerate)
            _emit_tune_event(
                event_type="upload_tune_completed",
                request_id=req_id,
                trace_id=trc_id,
                payload={
                    "steps": 0,
                    "fit": "warn",
                    "fallback": True,
                    "fallback_reason": f"agent 异常，已回退到 direct 模式: {fallback_error}",
                },
            )
            return {
                "ok": True,
                "request_id": req_id,
                "trace_id": trc_id,
                "mode": "direct",
                "fallback": True,
                "fallback_reason": f"agent 异常，已回退到 direct 模式: {fallback_error}",
                "request": {
                    "requested_mode": requested_mode,
                    "resolved_mode": "direct",
                },
                "features": direct_features,
                "evaluation": {"fit": "warn", "message": "direct 模式无迭代"},
                "audio_base64": base64.b64encode(result).decode("ascii"),
            }

    except Exception as e:
        logger.exception(
            "audio_tune_failed request_id=%s file=%s mode=%s error=%s",
            req_id,
            filename,
            resolved_mode if "resolved_mode" in locals() else mode,
            e,
        )
        try:
            os.remove(tmp_in_path)
        except Exception:
            pass
        return _err("audio_tune_failed", str(e), request_id=req_id, trace_id=trc_id)
