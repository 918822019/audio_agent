"""Agent 调参阶段：步骤事件与停止动作封装。"""

from __future__ import annotations

from typing import Any

from ..helpers import compute_step_elapsed_ms


def collect_upload_tune_step_event(
    *,
    event_sink: list[dict[str, Any]],
    step: int,
    action: str,
    fit: Any,
    error_db: Any,
    combined_score: float,
    thought: str,
    step_elapsed_ms: float,
    llm_used: bool | None = None,
    error_code: Any = None,
    include_llm_used: bool = False,
    include_error_code: bool = False,
) -> None:
    """收集单步上报事件并写入事件池。"""

    payload: dict[str, Any] = {
        "step": step,
        "action": action,
        "fit": fit,
        "error_db": error_db,
        "combined_score": round(float(combined_score), 4),
        "thought": thought,
        "step_elapsed_ms": round(float(step_elapsed_ms), 2),
    }
    if include_llm_used:
        payload["llm_used"] = bool(llm_used)
    if include_error_code:
        payload["error_code"] = error_code
    event_sink.append({"event_type": "upload_tune_step", "payload": payload})


def finalize_step_and_collect_event(
    *,
    history: list[dict[str, Any]],
    step_started_at: float,
    step_min_ms: int,
    thought: str,
    event_sink: list[dict[str, Any]],
    step: int,
    action: str,
    evaluation: dict[str, Any],
    combined_score: float,
    llm_used: bool | None = None,
    error_code: Any = None,
    include_llm_used: bool = False,
    include_error_code: bool = False,
) -> float:
    """补全当前 step 的耗时与 thought，并上报 step 事件。"""

    step_elapsed_ms = compute_step_elapsed_ms(step_started_at, step_min_ms)
    history[-1]["step_elapsed_ms"] = step_elapsed_ms
    history[-1]["thought"] = thought
    if llm_used is not None:
        history[-1]["llm_used"] = bool(llm_used)

    collect_upload_tune_step_event(
        event_sink=event_sink,
        step=step,
        action=action,
        fit=evaluation.get("fit"),
        error_db=evaluation.get("error_db"),
        combined_score=combined_score,
        thought=thought,
        step_elapsed_ms=step_elapsed_ms,
        llm_used=llm_used,
        error_code=error_code,
        include_llm_used=include_llm_used,
        include_error_code=include_error_code,
    )
    return step_elapsed_ms


def stop_iteration(
    *,
    actions: list[dict[str, Any]],
    history: list[dict[str, Any]],
    step: int,
    action_name: str,
    reason: str,
    combined_score: float,
    thought: str,
    step_started_at: float,
    step_min_ms: int,
    event_sink: list[dict[str, Any]],
    evaluation: dict[str, Any],
    llm_used: bool | None = None,
    error_code: Any = None,
    include_error_code: bool = False,
    extra_action_fields: dict[str, Any] | None = None,
) -> str:
    """统一封装“停止本轮迭代”动作并返回停止原因。"""

    action_item: dict[str, Any] = {
        "step": step,
        "action": action_name,
        "reason": reason,
        "combined_score": round(float(combined_score), 4),
    }
    if extra_action_fields:
        action_item.update(extra_action_fields)
    actions.append(action_item)

    finalize_step_and_collect_event(
        history=history,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        thought=thought,
        event_sink=event_sink,
        step=step,
        action=action_name,
        evaluation=evaluation,
        combined_score=combined_score,
        llm_used=llm_used,
        error_code=error_code,
        include_error_code=include_error_code,
    )
    return reason
