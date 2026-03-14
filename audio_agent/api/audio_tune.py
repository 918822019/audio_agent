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

from audio_agent.api.tune.contracts import STYLE_TARGET_CENTER_DB, STYLE_PROMPT_HINTS
from audio_agent.api.tune import profile_optimizer as profile_opt
from audio_agent.api.tune import llm_adapter
from audio_agent.api.tune import orchestrator

router = APIRouter()
logger = logging.getLogger("audio_agent.api.audio_tune")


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
    llm_adapter.maybe_load_env_file()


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
    return llm_adapter.extract_first_json_object(text)


def _extract_last_json_object(text: str) -> str | None:
    return llm_adapter.extract_last_json_object(text)


def _parse_llm_json_object(content: str) -> dict[str, Any]:
    return llm_adapter.parse_llm_json_object(content)


def _parse_llm_profile_from_text(content: str) -> dict[str, Any] | None:
    return llm_adapter.parse_llm_profile_from_text(content)


def _extract_llm_message_content(response_text: str) -> str:
    return llm_adapter.extract_llm_message_content(response_text)


def _style_from_prompt(prompt: str) -> dict[str, Any]:
    text = str(prompt or "").strip().lower()
    if not text:
        return {
            "style_id": "natural_chat",
            "confidence": 0.0,
            "reason": "empty_prompt_fallback",
            "matched": [],
            "scores": {key: 0.0 for key in STYLE_PROMPT_HINTS.keys()},
            "llm_trace": [
                {
                    "attempted": False,
                    "source": "keyword_fallback",
                    "reason": "empty_prompt_fallback",
                    "elapsed_ms": 0.0,
                }
            ],
        }

    scores = {key: 0.0 for key in STYLE_PROMPT_HINTS.keys()}
    matched = []
    for style_id, meta in STYLE_PROMPT_HINTS.items():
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
    return llm_adapter.llm_parse_prompt(
        prompt,
        style_target_center_db=STYLE_TARGET_CENTER_DB,
        style_fallback_fn=_style_from_prompt,
        api_key_override=api_key_override,
    )


def _safe_float(value: Any) -> float | None:
    try:
        val = float(value)
    except Exception:
        return None
    if not np.isfinite(val):
        return None
    return val


def _default_agent_profile() -> dict[str, float]:
    return profile_opt.default_agent_profile()


def _normalize_agent_profile(profile: dict[str, Any]) -> dict[str, float]:
    return profile_opt.normalize_agent_profile(profile)


def _apply_soft_compressor(
    audio: np.ndarray,
    ratio: float,
    threshold_db: float,
) -> np.ndarray:
    return profile_opt.apply_soft_compressor(audio, ratio, threshold_db)


def _apply_agent_profile(
    audio: np.ndarray,
    profile: dict[str, float],
) -> np.ndarray:
    return profile_opt.apply_agent_profile(audio, profile)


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
    return profile_opt.step_agent_profile(profile, features, target_center_db)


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
    return llm_adapter.llm_step_agent_profile(
        profile=profile,
        features=features,
        target_center_db=target_center_db,
        style_id=style_id,
        history=history,
        agent_tools=AGENT_TOOLS,
        execute_tool_fn=_execute_tool,
        numeric_step_fn=_step_agent_profile,
        api_key_override=api_key_override,
    )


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
                prompt_text = str(prompt or "").strip()
                use_llm_flag = _parse_bool_form(use_llm, default=True)
                request_api_key = str(llm_api_key or "").strip()
                parsed = (
                    _llm_parse_prompt(prompt_text, api_key_override=request_api_key)
                    if (prompt_text and use_llm_flag)
                    else _style_from_prompt(prompt_text)
                )
                style_id = str(parsed.get("style_id") or "natural_chat")
                target_center = float(STYLE_TARGET_CENTER_DB.get(style_id, -47.0))

                run_result = orchestrator.run_agent_tuning(
                    audio_data=np.asarray(audio_data, dtype=np.float64),
                    samplerate=int(samplerate),
                    style_id=style_id,
                    target_center=target_center,
                    max_steps=int(max_steps),
                    min_step_ms=int(min_step_ms),
                    use_llm=use_llm_flag,
                    request_api_key=request_api_key,
                    request_id=req_id,
                    trace_id=trc_id,
                    filename=filename,
                    apply_profile_fn=_apply_agent_profile,
                    extract_features_fn=_extract_audio_features,
                    evaluate_step_fn=_evaluate_agent_step,
                    numeric_step_fn=_step_agent_profile,
                    llm_step_fn=_llm_step_agent_profile,
                    default_profile_fn=_default_agent_profile,
                    emit_event_fn=_emit_tune_event,
                )

                applied = run_result["applied_audio"]
                profile = run_result["profile"]
                history = run_result["history"]
                actions = run_result["actions"]
                final_features = run_result["final_features"]
                final_evaluation = run_result["final_evaluation"]
                steps = run_result["steps"]
                step_min_ms = run_result["step_min_ms"]
                total_elapsed_ms = run_result["total_elapsed_ms"]

                with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_out:
                    _write_wav_file(tmp_out.name, applied, samplerate)
                    tmp_out_path = tmp_out.name
                with open(tmp_out_path, "rb") as f:
                    result = f.read()
                os.remove(tmp_in_path)
                os.remove(tmp_out_path)

                tuning_profile = {
                    "gain_db": round(float(profile.get("gain_db", 0.0)), 2),
                    "eq_low_db": round(float(profile.get("eq_low_db", 0.0)), 2),
                    "eq_presence_db": round(float(profile.get("eq_presence_db", 0.0)), 2),
                    "compressor_ratio": round(float(profile.get("compressor_ratio", 2.0)), 2),
                    "compressor_threshold_db": round(float(profile.get("compressor_threshold_db", -18.0)), 2),
                }

                return {
                    "ok": True,
                    "request_id": req_id,
                    "trace_id": trc_id,
                    "mode": "agent",
                    "style_id": style_id,
                    "target_center_db": target_center,
                    "max_steps": steps,
                    "min_step_ms": step_min_ms,
                    "total_elapsed_ms": round(float(total_elapsed_ms), 2),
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
