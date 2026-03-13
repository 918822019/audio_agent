from fastapi import APIRouter, UploadFile, File, Form
from audio_agent.analysis import fft, dynamics
from typing import Any, Callable, cast
import numpy as np
import time
import json
import urllib.request
import urllib.error
import logging

try:
    # 优先直接从模块导入函数，避免包级导出导致的属性缺失
    from audio_agent.decision.engine import tune_audio as _imported_tune_audio

    tune_audio_fn: Callable[[np.ndarray, int], np.ndarray] | None = _imported_tune_audio
except Exception:
    # 回退到包导入（兼容旧用法）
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
            raw = json.loads(resp.read().decode("utf-8"))
        content = ((raw.get("choices") or [{}])[0].get("message") or {}).get(
            "content"
        ) or ""
        parsed = json.loads(content) if content else {}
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
):
    # 保存临时文件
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
            "audio_tune_request requested_mode=%s resolved_mode=%s file=%s samplerate=%s samples=%s",
            requested_mode,
            resolved_mode,
            filename,
            samplerate,
            int(np.asarray(audio_data).size),
        )

        # 如果请求 agent 模式，使用迭代流程根据音频特征自动调参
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
                    "audio_tune_agent_prompt style=%s reason=%s confidence=%s use_llm=%s prompt_len=%s prompt=%s",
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

                if api_events is not None:
                    api_events.notify(
                        {
                            "type": "upload_tune_started",
                            "mode": "agent",
                            "filename": filename,
                            "max_steps": steps,
                            "samplerate": int(samplerate),
                            "samples": int(np.asarray(audio_data).size),
                        }
                    )

                for step in range(1, steps + 1):
                    step_started_at = time.perf_counter()
                    applied = _apply_agent_profile(audio_data, profile)
                    features = _extract_audio_features(applied, samplerate)
                    evaluation = _evaluate_agent_step(features, target_center)
                    action_name = "evaluate"

                    history.append(
                        {
                            "step": step,
                            "profile": dict(profile),
                            "features": features,
                            "evaluation": evaluation,
                            "step_elapsed_ms": 0.0,
                        }
                    )
                    logger.info(
                        "audio_tune_agent_step step=%s fit=%s error_db=%s gain_db=%.2f ratio=%.2f threshold_db=%.2f",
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
                        if api_events is not None:
                            api_events.notify(
                                {
                                    "type": "upload_tune_step",
                                    "step": step,
                                    "action": action_name,
                                    "fit": evaluation.get("fit"),
                                    "error_db": evaluation.get("error_db"),
                                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                                }
                            )
                        logger.info(
                            "audio_tune_agent_stop reason=fit_reached step=%s error_db=%s",
                            step,
                            evaluation.get("error_db"),
                        )
                        break

                    next_profile = _step_agent_profile(
                        profile,
                        features,
                        target_center,
                    )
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
                        if api_events is not None:
                            api_events.notify(
                                {
                                    "type": "upload_tune_step",
                                    "step": step,
                                    "action": action_name,
                                    "fit": evaluation.get("fit"),
                                    "error_db": evaluation.get("error_db"),
                                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                                }
                            )
                        logger.info(
                            "audio_tune_agent_stop reason=%s step=%s error_db=%s",
                            action_name,
                            step,
                            evaluation.get("error_db"),
                        )
                        break

                    action_name = "update_profile"
                    actions.append(
                        {
                            "step": step,
                            "action": action_name,
                            "from": dict(profile),
                            "to": dict(next_profile),
                            "error_db": evaluation.get("error_db"),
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

                    if api_events is not None:
                        api_events.notify(
                            {
                                "type": "upload_tune_step",
                                "step": step,
                                "action": action_name,
                                "fit": evaluation.get("fit"),
                                "error_db": evaluation.get("error_db"),
                                "step_elapsed_ms": round(step_elapsed_ms, 2),
                            }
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
                if api_events is not None:
                    api_events.notify(
                        {
                            "type": "upload_tune_completed",
                            "steps": len(history),
                            "fit": (
                                final_evaluation.get("fit")
                                if final_evaluation
                                else None
                            ),
                            "total_elapsed_ms": round(total_elapsed_ms, 2),
                        }
                    )
                logger.info(
                    "audio_tune_agent_done style=%s steps=%s fit=%s total_elapsed_ms=%.2f",
                    style_id,
                    len(history),
                    final_evaluation.get("fit") if final_evaluation else None,
                    float(total_elapsed_ms),
                )
                return {
                    "ok": True,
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
                # agent 流程出错，回退到 direct 模式
                logger.warning(
                    "audio_tune_agent_error fallback=direct file=%s error=%s",
                    filename,
                    agent_exc,
                )
                resolved_mode = "direct"

        # direct 回退分支 —— agent 失败后走这里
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
            return {
                "ok": True,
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
            "audio_tune_failed file=%s mode=%s error=%s",
            filename,
            resolved_mode if "resolved_mode" in locals() else mode,
            e,
        )
        try:
            os.remove(tmp_in_path)
        except Exception:
            pass
        return {"error": str(e)}
