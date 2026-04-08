# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/judgement/ab_judge_service.py
from __future__ import annotations

# flake8: noqa: E501
# ruff: noqa: E501

import base64
import time
from typing import Any, Callable

from audio_agent.llm.tuning import adapter as llm_adapter

JsonDict = dict[str, Any]
NotifyFn = Callable[[JsonDict], None]
ErrBuilderFn = Callable[..., JsonDict]

AB_JUDGE_ERROR_PREFIX_CODE_PAIRS: tuple[tuple[str, str], ...] = (
    ("ab_judge_missing_api_key", "ab_judge_missing_api_key"),
    ("ab_judge_gateway_error", "ab_judge_gateway_error"),
    ("ab_judge_http_error", "ab_judge_http_error"),
    ("ab_judge_network_error", "ab_judge_network_error"),
    ("ab_judge_parse_failed", "ab_judge_parse_failed"),
)

AB_JUDGE_SWAP_ROUNDS = 10


def _normalize_winner(value: Any) -> str:
    """执行 `_normalize_winner` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    raw = str(value or "").strip().lower()
    if raw in {"before", "sample_a", "a", "first", "left"}:
        return "before"
    if raw in {"after", "sample_b", "b", "second", "right"}:
        return "after"
    if raw in {"tie", "draw", "equal", "same", "平局", "相当"}:
        return "tie"
    return "tie"


def _safe_float(value: Any, default: float = 0.0) -> float:
    """执行 `_safe_float` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
        default (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    try:
        return float(value)
    except Exception:
        return float(default)


def _canonicalize_judge_round(*, judge: JsonDict, swapped: bool) -> JsonDict:
    """执行 `_canonicalize_judge_round` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    winner_local = _normalize_winner(judge.get("winner"))
    if swapped and winner_local == "before":
        winner = "after"
    elif swapped and winner_local == "after":
        winner = "before"
    else:
        winner = winner_local

    scores = judge.get("scores") if isinstance(judge.get("scores"), dict) else {}
    score_local_before = _safe_float(scores.get("before", scores.get("sample_a", 0.0)))
    score_local_after = _safe_float(scores.get("after", scores.get("sample_b", 0.0)))
    if swapped:
        score_before = score_local_after
        score_after = score_local_before
    else:
        score_before = score_local_before
        score_after = score_local_after

    return {
        "winner": winner,
        "confidence": max(
            0.0,
            min(1.0, _safe_float(judge.get("confidence"), 0.0)),
        ),
        "reason": str(judge.get("reason") or ""),
        "score_before": score_before,
        "score_after": score_after,
    }


def _aggregate_judge_rounds(rounds: list[JsonDict]) -> JsonDict:
    """执行 `_aggregate_judge_rounds` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        rounds (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    if not rounds:
        return {
            "winner": "tie",
            "confidence": 0.0,
            "reason": "AB 评测未获得有效轮次结果。",
            "scores": {"before": 0.0, "after": 0.0},
            "vote_stats": {"before": 0, "after": 0, "tie": 0},
            "rounds": 0,
        }

    vote_stats = {"before": 0, "after": 0, "tie": 0}
    score_before_sum = 0.0
    score_after_sum = 0.0
    winner_reason = ""
    winner_reason_conf = -1.0

    for item in rounds:
        winner = _normalize_winner(item.get("winner"))
        vote_stats[winner] += 1
        score_before_sum += _safe_float(item.get("score_before"), 0.0)
        score_after_sum += _safe_float(item.get("score_after"), 0.0)

    total_rounds = len(rounds)
    max_vote = max(vote_stats.values())
    winner_candidates = [key for key, value in vote_stats.items() if value == max_vote]
    winner = winner_candidates[0] if len(winner_candidates) == 1 else "tie"
    confidence = max_vote / float(total_rounds)

    if winner != "tie":
        for item in rounds:
            if _normalize_winner(item.get("winner")) != winner:
                continue
            conf = _safe_float(item.get("confidence"), 0.0)
            if conf > winner_reason_conf:
                winner_reason_conf = conf
                winner_reason = str(item.get("reason") or "")

    if not winner_reason:
        winner_reason = "连续 10 次交换评判后，结果仍不分伯仲。"

    return {
        "winner": winner,
        "confidence": round(confidence, 4),
        "reason": winner_reason,
        "scores": {
            "before": round(score_before_sum / float(total_rounds), 4),
            "after": round(score_after_sum / float(total_rounds), 4),
        },
        "vote_stats": vote_stats,
        "rounds": total_rounds,
    }


def _run_swapped_ab_judge_rounds(
    *,
    prompt: str,
    before_b64: str,
    after_b64: str,
    mime_type: str,
    before_mime_type: str | None,
    after_mime_type: str | None,
    llm_api_key: str,
) -> JsonDict:
    """执行 `_run_swapped_ab_judge_rounds` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    rounds: list[JsonDict] = []
    raw_rounds: list[JsonDict] = []
    started = time.perf_counter()

    for index in range(AB_JUDGE_SWAP_ROUNDS):
        swapped = (index % 2) == 1
        round_before_b64 = after_b64 if swapped else before_b64
        round_after_b64 = before_b64 if swapped else after_b64
        round_before_mime = after_mime_type if swapped else before_mime_type
        round_after_mime = before_mime_type if swapped else after_mime_type

        judge = llm_adapter.llm_ab_judge_audio_pair(
            prompt=prompt,
            before_audio_base64=round_before_b64,
            after_audio_base64=round_after_b64,
            mime_type=str(mime_type or "audio/wav").strip() or "audio/wav",
            before_mime_type=round_before_mime,
            after_mime_type=round_after_mime,
            api_key_override=(str(llm_api_key or "").strip() or None),
        )
        canonical = _canonicalize_judge_round(judge=judge, swapped=swapped)
        rounds.append(canonical)
        raw_rounds.append(
            {
                "round": index + 1,
                "swapped": swapped,
                "winner": canonical["winner"],
                "confidence": canonical["confidence"],
            }
        )

    aggregated = _aggregate_judge_rounds(rounds)
    aggregated["elapsed_ms"] = round(
        (time.perf_counter() - started) * 1000.0,
        2,
    )
    aggregated["round_details"] = raw_rounds
    return aggregated


def _build_server_event(
    *, event_type: str, request_id: str, trace_id: str, payload: JsonDict
) -> JsonDict:
    """执行 `_build_server_event` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    return {
        "event_type": event_type,
        "request_id": request_id,
        "trace_id": trace_id,
        "source": "api.server",
        "payload": payload,
    }


def _emit_ab_judge_started(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    mime_type: str,
    prompt: str,
) -> None:
    """执行 `_emit_ab_judge_started` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    notify_fn(
        _build_server_event(
            event_type="ab_judge_started",
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "mime_type": mime_type,
                "prompt_len": len(prompt),
            },
        )
    )


def _emit_ab_judge_completed(
    *,
    notify_fn: NotifyFn,
    request_id: str,
    trace_id: str,
    payload: JsonDict,
) -> None:
    """执行 `_emit_ab_judge_completed` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    notify_fn(
        _build_server_event(
            event_type="ab_judge_completed",
            request_id=request_id,
            trace_id=trace_id,
            payload=payload,
        )
    )


def _ab_judge_error_code(message: str) -> str:
    """执行 `_ab_judge_error_code` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        message (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    msg = str(message or "")
    for prefix, code in AB_JUDGE_ERROR_PREFIX_CODE_PAIRS:
        if msg.startswith(prefix):
            return code
    return "ab_judge_failed"


def _extract_ab_judge_meta(message: str) -> JsonDict:
    """执行 `_extract_ab_judge_meta` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        message (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    meta: JsonDict = {}
    for part in str(message or "").split("|"):
        chunk = part.strip()
        if "=" not in chunk:
            continue
        key, value = chunk.split("=", 1)
        key = key.strip()
        if key in {
            "evaluation_mode",
            "evaluation_note",
            "audio_input_error",
            "text_fallback_error",
        }:
            meta[key] = value.strip()
    return meta


def _build_ab_judge_success_response(
    *,
    judge: JsonDict,
    request_id: str,
    trace_id: str,
) -> JsonDict:
    """执行 `_build_ab_judge_success_response` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    winner = str(judge.get("winner") or "tie")
    confidence = float(judge.get("confidence") or 0.0)
    reason = str(judge.get("reason") or "")
    scores = judge.get("scores") or {"before": 0.0, "after": 0.0}
    elapsed_ms = float(judge.get("elapsed_ms") or 0.0)
    return {
        "ok": True,
        "request_id": request_id,
        "trace_id": trace_id,
        "winner": winner,
        "confidence": confidence,
        "reason": reason,
        "scores": scores,
        "elapsed_ms": elapsed_ms,
        "model": judge.get("model"),
        "api_url": judge.get("api_url"),
        "evaluation_mode": judge.get("evaluation_mode"),
        "evaluation_note": judge.get("evaluation_note"),
        "audio_input_error": judge.get("audio_input_error"),
        "vote_stats": judge.get("vote_stats"),
        "rounds": judge.get("rounds"),
        "round_details": judge.get("round_details"),
    }


def run_make_ab_judge_result(
    *,
    prompt: str,
    before_bytes: bytes,
    after_bytes: bytes,
    mime_type: str,
    before_mime_type: str | None,
    after_mime_type: str | None,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    notify_fn: NotifyFn,
    err_builder: ErrBuilderFn,
    log_error_fn: Callable[..., None],
) -> JsonDict:
    """运行make ab judge result。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    if not str(prompt or "").strip() or not before_bytes or not after_bytes:
        return err_builder(
            code="ab_judge_invalid_request",
            message=(
                "ab_judge_invalid_request: " "prompt and audio files are required"
            ),
            request_id=request_id,
            trace_id=trace_id,
        )

    before_b64 = base64.b64encode(before_bytes).decode("ascii")
    after_b64 = base64.b64encode(after_bytes).decode("ascii")

    _emit_ab_judge_started(
        notify_fn=notify_fn,
        request_id=request_id,
        trace_id=trace_id,
        mime_type=mime_type,
        prompt=prompt,
    )

    try:
        judge = _run_swapped_ab_judge_rounds(
            prompt=prompt,
            before_b64=before_b64,
            after_b64=after_b64,
            mime_type=mime_type,
            before_mime_type=before_mime_type,
            after_mime_type=after_mime_type,
            llm_api_key=llm_api_key,
        )
        out = _build_ab_judge_success_response(
            judge=judge,
            request_id=request_id,
            trace_id=trace_id,
        )
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "ok": True,
                "winner": out["winner"],
                "confidence": out["confidence"],
                "elapsed_ms": out["elapsed_ms"],
            },
        )
        return out
    except Exception as exc:
        message = str(exc)
        code = _ab_judge_error_code(message)
        detail_preview = message[:800]
        meta = _extract_ab_judge_meta(message)
        log_error_fn(
            "ab_judge_failed error_code=%s message=%s detail_preview=%s",
            code,
            message,
            detail_preview,
            **meta,
        )
        _emit_ab_judge_completed(
            notify_fn=notify_fn,
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "ok": False,
                "error_code": code,
                "error": message,
                "error_detail": detail_preview,
            },
        )
        return err_builder(
            code=code,
            message=f"{message} | detail={detail_preview}",
            request_id=request_id,
            trace_id=trace_id,
        )
