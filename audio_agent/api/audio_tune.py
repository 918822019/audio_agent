from fastapi import APIRouter, UploadFile, File, Response, Form
from audio_agent.analysis import fft, dynamics
from typing import Any, Callable, cast
import numpy as np
import time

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
    mode: str = Form("direct"),
    max_steps: int = Form(5),
    min_step_ms: int = Form(120),
):
    # 保存临时文件
    filename = file.filename or "upload.wav"
    suffix = os.path.splitext(filename)[-1]
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp_in:
        tmp_in.write(file.file.read())
        tmp_in_path = tmp_in.name

    try:
        audio_data, samplerate = fft.process_audio_file(tmp_in_path)

        # 如果请求 agent 模式，使用迭代流程根据音频特征自动调参
        if str(mode).strip().lower() == "agent":
            steps = max(1, min(12, int(max_steps)))
            step_min_ms = max(0, min(2000, int(min_step_ms)))
            target_center = -47.0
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
                    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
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
                            final_evaluation.get("fit") if final_evaluation else None
                        ),
                        "total_elapsed_ms": round(total_elapsed_ms, 2),
                    }
                )
            return {
                "ok": True,
                "mode": "agent",
                "target_center_db": target_center,
                "max_steps": steps,
                "min_step_ms": step_min_ms,
                "total_elapsed_ms": round(total_elapsed_ms, 2),
                "history": history,
                "actions": actions,
                "tuning_profile": tuning_profile,
                "features": final_features,
                "evaluation": final_evaluation,
                "audio_base64": base64.b64encode(result).decode("ascii"),
            }

        # 保持原有直接返回调优音频的行为
        if tune_audio_fn is None:
            raise RuntimeError("tune_audio not available in decision.engine")
        tuned_data = tune_audio_fn(audio_data, samplerate)
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=".wav",
        ) as tmp_out:
            _write_wav_file(tmp_out.name, tuned_data, samplerate)
            tmp_out_path = tmp_out.name
        with open(tmp_out_path, "rb") as f:
            result = f.read()
        os.remove(tmp_in_path)
        os.remove(tmp_out_path)
        return Response(content=result, media_type="audio/wav")
    except Exception as e:
        try:
            os.remove(tmp_in_path)
        except Exception:
            pass
        return {"error": str(e)}
