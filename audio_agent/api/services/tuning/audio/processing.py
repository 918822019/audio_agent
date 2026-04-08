# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/audio/processing.py
from __future__ import annotations

import io
import wave
from typing import Any, cast

import numpy as np

from audio_agent.analysis.features import band_levels_db

FIT_GOOD_MAX_ERROR_DB = 1.5
FIT_OK_MAX_ERROR_DB = 4.0
WAV_SAMPLE_WIDTH_BYTES_PCM16 = 2


def to_mono_float64(audio: np.ndarray) -> np.ndarray:
    """执行 `to_mono_float64` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        audio (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    arr = np.asarray(audio)
    if arr.ndim == 1:
        mono = arr
    else:
        mono = np.mean(arr, axis=1)

    if np.issubdtype(mono.dtype, np.integer):
        info = np.iinfo(mono.dtype)
        max_abs = float(max(abs(info.min), info.max))
        out = mono.astype(np.float64) / max_abs
    else:
        out = mono.astype(np.float64)

    peak = float(np.max(np.abs(out))) if out.size else 0.0
    if peak > 1.0:
        out = out / peak
    return out


def wav_bytes_from_float64(audio: np.ndarray, samplerate: int) -> bytes:
    """执行 `wav_bytes_from_float64` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        audio (Any): 参数说明。
        samplerate (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    arr = np.asarray(audio, dtype=np.float64).reshape(-1)
    arr = np.clip(arr, -1.0, 1.0)
    dither = (
        np.random.default_rng().uniform(-1.0, 1.0, arr.shape)
        + np.random.default_rng().uniform(-1.0, 1.0, arr.shape)
    ) / 32767.0
    pcm = np.clip(np.round(arr * 32767.0 + dither), -32768.0, 32767.0).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(WAV_SAMPLE_WIDTH_BYTES_PCM16)
        wf.setframerate(int(samplerate))
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()


def extract_features(audio: np.ndarray, samplerate: int) -> dict[str, Any]:
    """提取features。自动生成注释，请校验并补充。
    
    Args:
        audio (Any): 参数说明。
        samplerate (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    arr = np.asarray(audio, dtype=np.float64).reshape(-1)
    if arr.size == 0:
        return {
            "avg_rms_db": None,
            "peak_db": None,
            "dynamic_span_db": None,
            "bands": {},
        }

    rms = float(np.sqrt(np.mean(arr * arr)))
    peak = float(np.max(np.abs(arr)))

    def _db(v: float) -> float:
        """执行 `_db` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            v (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return 20.0 * np.log10(max(v, 1e-12))

    rms_db = _db(rms)
    peak_db = _db(peak)
    dynamic_span_db = max(0.0, peak_db - rms_db)

    bands: dict[str, float] = {}
    try:
        bands = band_levels_db(arr, samplerate)
    except Exception:
        pass

    return {
        "avg_rms_db": round(float(rms_db), 3),
        "peak_db": round(float(peak_db), 3),
        "dynamic_span_db": round(float(dynamic_span_db), 3),
        "bands": bands,
    }


def evaluate_step(
    features: dict[str, Any],
    target_center: float,
    eq_target: dict[str, float] | None = None,
) -> dict[str, Any]:
    """执行 `evaluate_step` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        features (Any): 参数说明。
        target_center (Any): 参数说明。
        eq_target (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    rms_db = features.get("avg_rms_db")
    if not isinstance(rms_db, (int, float)):
        return {"fit": "warn", "error_db": None, "message": "missing_rms"}

    error_db = float(target_center) - float(rms_db)
    abs_err = abs(error_db)
    if abs_err <= FIT_GOOD_MAX_ERROR_DB:
        fit = "good"
    elif abs_err <= FIT_OK_MAX_ERROR_DB:
        fit = "ok"
    else:
        fit = "warn"

    result: dict[str, Any] = {
        "fit": fit,
        "error_db": round(float(error_db), 3),
        "target_center_db": float(target_center),
    }

    bands = features.get("bands")
    if isinstance(bands, dict) and bands:
        band_values = cast(dict[str, Any], bands)
        band_low = band_values.get("30-150Hz")
        band_mid = band_values.get("150-500Hz")
        band_high = band_values.get("500-5000Hz")
        if isinstance(band_low, (int, float)) and isinstance(band_mid, (int, float)):
            result["low_mid_balance_db"] = round(float(band_low) - float(band_mid), 2)
        if isinstance(band_high, (int, float)) and isinstance(band_mid, (int, float)):
            result["high_mid_balance_db"] = round(float(band_high) - float(band_mid), 2)

    if eq_target:
        result["eq_target"] = eq_target

    return result


def decode_audio_bytes(raw: bytes) -> tuple[np.ndarray, int]:
    """解码audio bytes。自动生成注释，请校验并补充。
    
    Args:
        raw (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        with wave.open(io.BytesIO(raw), "rb") as wf:
            sr = int(wf.getframerate())
            ch = int(wf.getnchannels())
            sw = int(wf.getsampwidth())
            n = int(wf.getnframes())
            frames = wf.readframes(n)
        if sw != WAV_SAMPLE_WIDTH_BYTES_PCM16:
            raise RuntimeError("unsupported_wav_sampwidth")
        audio_i16 = np.frombuffer(frames, dtype=np.int16)
        if ch > 1:
            audio_i16 = audio_i16.reshape(-1, ch)
        return to_mono_float64(audio_i16), sr
    except Exception:
        pass

    try:
        import soundfile as sf  # type: ignore

        sf_any = cast(Any, sf)
        decoded = cast(tuple[Any, Any], sf_any.read(io.BytesIO(raw), always_2d=False))
        data, sr = decoded
        return to_mono_float64(np.asarray(data)), int(sr)
    except Exception as e:
        raise RuntimeError(f"audio_decode_failed:{e}")
