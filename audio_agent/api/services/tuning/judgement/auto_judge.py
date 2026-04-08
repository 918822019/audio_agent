# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/judgement/auto_judge.py
from __future__ import annotations

import base64
from typing import Any, Callable, cast

import numpy as np

from audio_agent.api.tune import profile_optimizer

JsonDict = dict[str, Any]
MakeAbJudgeResultFn = Callable[..., JsonDict]
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]


    return any(token in text for token in keywords)
    """执行 `_contains_any` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        text (Any): 参数说明。
        keywords (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


def _build_cognition(
    *,
    auto_judge: dict[str, Any] | None,
    prompt_text: str,
    strategy: str,
    status: str,
    adjustment_count: int,
) -> JsonDict:
    """执行 `_build_cognition` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    reason = str((auto_judge or {}).get("reason") or "").strip().lower()
    prompt_lower = str(prompt_text or "").strip().lower()

    acoustic_signals: list[str] = []
    intent_signals: list[str] = []

    if _contains_any(reason, ("muffled", "沉闷", "隔了一层", "隔纱")):
        acoustic_signals.append("muffled")
    if _contains_any(reason, ("muddy", "boomy", "浑浊", "发闷")):
        acoustic_signals.append("muddy")
    if _contains_any(reason, ("thin", "harsh", "刺耳", "太亮")):
        acoustic_signals.append("thin_or_harsh")
    if _contains_any(reason, ("weak", "远", "不够贴耳", "穿透力不如")):
        acoustic_signals.append("weak_presence")

    if _contains_any(prompt_lower, ("御姐", "贴耳", "磁性", "压迫感")):
        intent_signals.append("close_and_magnetic")

    confidence = min(
        1.0,
        0.35 + 0.12 * adjustment_count + 0.08 * len(acoustic_signals),
    )

    return {
        "strategy": strategy,
        "status": status,
        "acoustic_signals": acoustic_signals,
        "intent_signals": intent_signals,
        "adjustment_count": int(adjustment_count),
        "confidence": round(float(confidence), 3),
    }


def _float_or_none(value: Any) -> float | None:
    """执行 `_float_or_none` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        result = float(value)
    except Exception:
        return None
    if not np.isfinite(result):
        return None
    return float(result)


def winner_rank(value: str) -> int:
    """执行 `winner_rank` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    winner = str(value or "").strip().lower()
    if winner == "after":
        return 2
    if winner == "tie":
        return 1
    if winner == "before":
        return 0
    return -1


def auto_judge_rank(
    auto_judge: dict[str, Any] | None,
) -> tuple[int, float, float]:
    """执行 `auto_judge_rank` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        auto_judge (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not isinstance(auto_judge, dict) or auto_judge.get("ok") is not True:
        return (-1, float("-inf"), 0.0)

    scores = auto_judge.get("scores")
    after_score = None
    if isinstance(scores, dict):
        score_values = cast(dict[str, Any], scores)
        after_score = _float_or_none(score_values.get("after"))
    confidence = _float_or_none(auto_judge.get("confidence")) or 0.0
    return (
        winner_rank(str(auto_judge.get("winner") or "")),
        after_score if after_score is not None else float("-inf"),
        float(confidence),
    )


def apply_auto_judge(
    *,
    out: JsonDict,
    prompt_text: str,
    raw: bytes,
    upload_file: Any,
    api_key_for_step: str,
    request_id: str,
    trace_id: str,
    make_ab_judge_result_fn: MakeAbJudgeResultFn,
    notify_fn: NotifyFn,
    err_builder: ErrBuilderFn,
) -> None:
    """应用auto judge。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    prompt_for_judge = str(prompt_text or "").strip()
    if not prompt_for_judge:
        return

    before_mime_type = (
        str(getattr(upload_file, "content_type", "") or "").strip()
        or "audio/wav"
    )
    after_mime_type = "audio/wav"

    try:
        after_b64 = out.get("audio_base64")
        after_bytes = (
            base64.b64decode(after_b64)
            if isinstance(after_b64, str) and after_b64.strip()
            else b""
        )
    except Exception:
        after_bytes = b""

    auto_result = make_ab_judge_result_fn(
        prompt=prompt_for_judge,
        before_bytes=raw,
        after_bytes=after_bytes,
        mime_type="audio/wav",
        before_mime_type=before_mime_type,
        after_mime_type=after_mime_type,
        llm_api_key=api_key_for_step,
        request_id=request_id,
        trace_id=trace_id,
        notify_fn=notify_fn,
        err_builder=err_builder,
    )

    if auto_result.get("ok") is True:
        out["auto_judge"] = {
            "enabled": True,
            "ok": True,
            "winner": auto_result.get("winner"),
            "confidence": auto_result.get("confidence"),
            "reason": auto_result.get("reason"),
            "scores": auto_result.get("scores"),
            "elapsed_ms": auto_result.get("elapsed_ms"),
            "model": auto_result.get("model"),
            "api_url": auto_result.get("api_url"),
            "evaluation_mode": auto_result.get("evaluation_mode"),
            "evaluation_note": auto_result.get("evaluation_note"),
            "audio_input_error": auto_result.get("audio_input_error"),
        }
        return

    err_value = auto_result.get("error")
    err_obj: dict[str, Any] = (
        dict(cast(dict[str, Any], err_value)) if isinstance(err_value, dict) else {}
    )
    code = str(err_obj.get("code") or "ab_judge_failed")
    message = str(err_obj.get("message") or "").strip()
    out["auto_judge"] = {
        "enabled": True,
        "ok": False,
        "error_code": code,
        "reason": code,
        "error_detail": message,
        "evaluation_mode": auto_result.get("evaluation_mode"),
        "evaluation_note": auto_result.get("evaluation_note"),
        "audio_input_error": auto_result.get("audio_input_error"),
        "text_fallback_error": auto_result.get("text_fallback_error"),
    }


def refine_profile_for_next_round(
    *,
    current_profile: dict[str, Any],
    auto_judge: dict[str, Any] | None,
    prompt_text: str,
) -> tuple[dict[str, float] | None, str]:
    """执行 `refine_profile_for_next_round` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    next_profile, note, _ = refine_profile_for_next_round_with_cognition(
        current_profile=current_profile,
        auto_judge=auto_judge,
        prompt_text=prompt_text,
    )
    return next_profile, note


def refine_profile_for_next_round_with_cognition(
    *,
    current_profile: dict[str, Any],
    auto_judge: dict[str, Any] | None,
    prompt_text: str,
) -> tuple[dict[str, float] | None, str, JsonDict]:
    """执行 `refine_profile_for_next_round_with_cognition` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    if not isinstance(auto_judge, dict) or auto_judge.get("ok") is not True:
        return (
            None,
            "auto_judge_unavailable",
            _build_cognition(
                auto_judge=auto_judge,
                prompt_text=prompt_text,
                strategy="hold",
                status="auto_judge_unavailable",
                adjustment_count=0,
            ),
        )
    if str(auto_judge.get("winner") or "").strip().lower() == "after":
        return (
            None,
            "after_already_better",
            _build_cognition(
                auto_judge=auto_judge,
                prompt_text=prompt_text,
                strategy="hold",
                status="after_already_better",
                adjustment_count=0,
            ),
        )

    reason = str(auto_judge.get("reason") or "").strip().lower()
    prompt_lower = str(prompt_text or "").strip().lower()
    profile = profile_optimizer.normalize_agent_profile(current_profile or {})
    next_profile = dict(profile)
    notes: list[str] = []

    def _adj(key: str, delta: float, note: str) -> None:
        """执行 `_adj` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            key (Any): 参数说明。
            delta (Any): 参数说明。
            note (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        next_profile[key] = float(next_profile.get(key, 0.0)) + float(delta)
        notes.append(note)

    _adj("eq_presence_db", 0.4, "presence +0.4")
    _adj("eq_low_db", -0.3, "low -0.3")
    _adj("compressor_ratio", -0.15, "ratio -0.15")
    _adj("compressor_threshold_db", 1.0, "threshold +1.0")

    if any(token in reason for token in ("muffled", "沉闷", "隔了一层", "隔纱")):
        _adj("eq_presence_db", 0.9, "presence +0.9")
        _adj("eq_low_db", -0.6, "low -0.6")
        _adj("compressor_ratio", -0.2, "ratio -0.2")
        _adj("compressor_threshold_db", 1.5, "threshold +1.5")

    if any(token in reason for token in ("muddy", "boomy", "浑浊", "发闷")):
        _adj("eq_low_db", -0.8, "low -0.8")
        _adj("eq_presence_db", 0.5, "presence +0.5")

    if any(token in reason for token in ("thin", "harsh", "刺耳", "太亮")):
        _adj("eq_presence_db", -0.9, "presence -0.9")
        _adj("eq_low_db", 0.5, "low +0.5")
        _adj("gain_db", -0.2, "gain -0.2")

    if any(token in reason for token in ("weak", "远", "不够贴耳", "穿透力不如")):
        _adj("gain_db", 0.35, "gain +0.35")
        _adj("eq_presence_db", 0.5, "presence +0.5")

    if any(token in prompt_lower for token in ("御姐", "贴耳", "磁性", "压迫感")):
        _adj("eq_presence_db", 0.25, "presence +0.25")

    normalized = profile_optimizer.normalize_agent_profile(next_profile)
    if normalized == profile:
        return (
            None,
            "no_effective_adjustment",
            _build_cognition(
                auto_judge=auto_judge,
                prompt_text=prompt_text,
                strategy="hold",
                status="no_effective_adjustment",
                adjustment_count=0,
            ),
        )

    return (
        normalized,
        "；".join(notes),
        _build_cognition(
            auto_judge=auto_judge,
            prompt_text=prompt_text,
            strategy="refine",
            status="profile_refined",
            adjustment_count=len(notes),
        ),
    )


def build_iteration_entry(
    *,
    round_index: int,
    round_elapsed_ms: float,
    profile_seed: dict[str, float] | None,
    refinement_note: str,
    out: JsonDict,
    cognition: JsonDict | None = None,
) -> JsonDict:
    """构建iteration entry。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    auto_judge_value = out.get("auto_judge")
    auto_judge: dict[str, Any] = (
        dict(cast(dict[str, Any], auto_judge_value).items())
        if isinstance(auto_judge_value, dict)
        else {}
    )
    scores_value = auto_judge.get("scores")
    scores: dict[str, Any] = (
        dict(cast(dict[str, Any], scores_value).items())
        if isinstance(scores_value, dict)
        else {}
    )
    return {
        "round": int(round_index),
        "round_elapsed_ms": round(float(round_elapsed_ms), 2),
        "seed_profile": (dict(profile_seed) if isinstance(profile_seed, dict) else {}),
        "refinement_note": str(refinement_note or ""),
        "best_step": out.get("best_step"),
        "best_score": out.get("best_score"),
        "stop_reason": out.get("stop_reason"),
        "tuning_profile": out.get("tuning_profile") or {},
        "evaluation": out.get("evaluation") or {},
        "auto_judge": {
            "ok": bool(auto_judge.get("ok")),
            "winner": auto_judge.get("winner"),
            "confidence": auto_judge.get("confidence"),
            "reason": auto_judge.get("reason"),
            "before_score": scores.get("before"),
            "after_score": scores.get("after"),
        },
        "cognition": dict(cognition or {}),
    }