# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/features/voice.py
from __future__ import annotations

from typing import Dict, Optional, Tuple

import numpy as np

from .common import _EPS, _frame_rms, _safe_float, _to_mono_float64


def yin_f0(
    signal: np.ndarray,
    samplerate: float,
    frame_size: int = 2048,
    hop: int = 512,
    fmin: float = 50.0,
    fmax: float = 500.0,
    threshold: float = 0.1,
) -> Tuple[np.ndarray, np.ndarray]:
    """执行 `yin_f0` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        fmin (Any): 参数说明。
        fmax (Any): 参数说明。
        threshold (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    n = x.shape[0]
    if n < frame_size or samplerate <= 0:
        return np.array([0.0]), np.array([0.0])

    n_minlag = max(1, int(samplerate / max(fmax, 1.0)))
    n_maxlag = max(n_minlag + 1, int(samplerate / max(fmin, 1.0)))

    def _diff_fn(frame: np.ndarray, maxlag: int) -> np.ndarray:
        """执行 `_diff_fn` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            frame (Any): 参数说明。
            maxlag (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        diff = np.zeros(maxlag + 1, dtype=np.float64)
        for tau in range(1, maxlag + 1):
            delta = frame[:-tau] - frame[tau:]
            diff[tau] = np.sum(delta * delta)
        return diff

    def _cmnd(diff: np.ndarray) -> np.ndarray:
        """执行 `_cmnd` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            diff (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        out = np.zeros_like(diff)
        out[0] = 1.0
        running = 0.0
        for tau in range(1, len(diff)):
            running += diff[tau]
            out[tau] = diff[tau] * tau / running if running > _EPS else 1.0
        return out

    times = []
    f0s = []
    window = np.hanning(frame_size)

    for index in range(0, n - frame_size + 1, hop):
        frame = x[index : index + frame_size] * window
        diff = _diff_fn(frame, n_maxlag)
        cmnd = _cmnd(diff)

        candidates = np.where(cmnd[n_minlag:] < threshold)[0]
        if candidates.size == 0:
            f0 = 0.0
        else:
            tau = candidates[0] + n_minlag
            if 1 <= tau < len(cmnd) - 1:
                a, b, c = cmnd[tau - 1], cmnd[tau], cmnd[tau + 1]
                den = a + c - 2 * b
                if abs(den) > _EPS:
                    tau = tau + (a - c) / (2.0 * den)
            f0 = float(samplerate / tau) if tau > 0 else 0.0

        times.append((index + frame_size / 2) / samplerate)
        f0s.append(f0)

    return (
        np.asarray(times, dtype=np.float64),
        np.asarray(f0s, dtype=np.float64),
    )


def f0_stats(f0s: np.ndarray) -> Dict[str, float]:
    """执行 `f0_stats` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        f0s (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    f0 = np.asarray(f0s, dtype=np.float64)
    valid = f0 > 0
    if not np.any(valid):
        return {"mean": 0.0, "median": 0.0, "valid_ratio": 0.0}
    values = f0[valid]
    return {
        "mean": _safe_float(np.mean(values)),
        "median": _safe_float(np.median(values)),
        "valid_ratio": _safe_float(np.mean(valid)),
    }


def voice_activity_ratio(
    signal: np.ndarray,
    frame_size: int = 2048,
    hop: int = 1024,
    percentile: float = 30.0,
) -> float:
    """执行 `voice_activity_ratio` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        frame_size (Any): 参数说明。
        hop (Any): 参数说明。
        percentile (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    frms = _frame_rms(signal, frame_size=frame_size, hop=hop)
    if frms.size == 0:
        return 0.0
    thr = np.percentile(frms, np.clip(percentile, 0.0, 100.0))
    return _safe_float(np.mean(frms > thr))


def wpm_from_transcript(transcript: str, duration_seconds: float) -> float:
    """执行 `wpm_from_transcript` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        transcript (Any): 参数说明。
        duration_seconds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if duration_seconds <= 0:
        return 0.0
    words = len(str(transcript).split())
    return _safe_float(words / (duration_seconds / 60.0))


def wpm_estimate(
    signal: np.ndarray,
    samplerate: float,
    transcript: Optional[str] = None,
    avg_wps: float = 2.0,
) -> float:
    """执行 `wpm_estimate` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        signal (Any): 参数说明。
        samplerate (Any): 参数说明。
        transcript (Any): 参数说明。
        avg_wps (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    x = _to_mono_float64(signal)
    if samplerate <= 0:
        return 0.0
    dur = len(x) / float(samplerate)
    if dur <= 0:
        return 0.0
    if transcript is not None:
        return wpm_from_transcript(transcript, dur)
    vad = voice_activity_ratio(x)
    est_words = vad * dur * float(avg_wps)
    return _safe_float(est_words / (dur / 60.0))


def pitch_change_rate(f0s: np.ndarray, hop_seconds: float) -> float:
    """执行 `pitch_change_rate` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        f0s (Any): 参数说明。
        hop_seconds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if hop_seconds <= 0:
        return 0.0
    f0 = np.asarray(f0s, dtype=np.float64)
    valid = f0[f0 > 0]
    if valid.size < 2:
        return 0.0
    return _safe_float(np.mean(np.abs(np.diff(valid))) / hop_seconds)
