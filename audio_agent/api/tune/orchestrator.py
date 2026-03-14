from __future__ import annotations

from typing import Any, Callable
import numpy as np
import time


def run_agent_tuning(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    request_id: str,
    trace_id: str,
    filename: str,
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    numeric_step_fn: Callable[[dict[str, float], dict[str, Any], float], dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
    emit_event_fn: Callable[..., None],
) -> dict[str, Any]:
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    profile = default_profile_fn()
    history = []
    actions = []
    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    emit_event_fn(
        event_type="upload_tune_started",
        request_id=request_id,
        trace_id=trace_id,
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
        applied = apply_profile_fn(audio_data, profile)
        features = extract_features_fn(applied, samplerate)
        evaluation = evaluate_step_fn(features, target_center)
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

        final_features = features
        final_evaluation = evaluation

        if evaluation.get("fit") == "good":
            action_name = "stop_fit_good"
            step_thought = "当前拟合已达标，停止迭代。"
            actions.append({"step": step, "action": action_name, "reason": "fit_reached"})
            step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
            history[-1]["thought"] = step_thought
            emit_event_fn(
                event_type="upload_tune_step",
                request_id=request_id,
                trace_id=trace_id,
                payload={
                    "step": step,
                    "action": action_name,
                    "fit": evaluation.get("fit"),
                    "error_db": evaluation.get("error_db"),
                    "thought": step_thought,
                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                },
            )
            break

        if use_llm:
            llm_result = llm_step_fn(
                profile=profile,
                features=features,
                target_center_db=target_center,
                style_id=style_id,
                history=history,
                api_key_override=request_api_key,
            )
            next_profile = llm_result["next_profile"]
            step_thought = llm_result["thought"]
            step_llm_used = llm_result["llm_used"]
            llm_tool_name = llm_result.get("tool_name", "adjust_all")
            llm_tool_args = llm_result.get("tool_args", {})
            llm_error_code = llm_result.get("error_code")
        else:
            next_profile = numeric_step_fn(profile, features, target_center)
            step_thought = f"数值公式调参：error_db={evaluation.get('error_db')}"
            llm_tool_name = "numeric"
            llm_tool_args = {}
            llm_error_code = None

        history[-1]["thought"] = step_thought
        history[-1]["llm_used"] = step_llm_used

        if use_llm and llm_tool_name == "finish":
            action_name = "stop_llm_finish"
            actions.append(
                {
                    "step": step,
                    "action": action_name,
                    "tool": llm_tool_name,
                    "reason": str(llm_tool_args.get("reason", "LLM 主动判断达标")),
                    "thought": step_thought,
                    "llm_used": step_llm_used,
                    "error_code": llm_error_code,
                }
            )
            step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
            emit_event_fn(
                event_type="upload_tune_step",
                request_id=request_id,
                trace_id=trace_id,
                payload={
                    "step": step,
                    "action": action_name,
                    "fit": evaluation.get("fit"),
                    "error_db": evaluation.get("error_db"),
                    "thought": step_thought,
                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                    "error_code": llm_error_code,
                },
            )
            break

        if next_profile == profile:
            action_name = "stop_no_profile_change"
            error_db = evaluation.get("error_db")
            if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
                action_name = "stop_profile_limit_reached"
            actions.append(
                {
                    "step": step,
                    "action": action_name,
                    "reason": "profile_converged",
                    "thought": step_thought,
                    "llm_used": step_llm_used,
                    "error_code": llm_error_code,
                }
            )
            step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
            emit_event_fn(
                event_type="upload_tune_step",
                request_id=request_id,
                trace_id=trace_id,
                payload={
                    "step": step,
                    "action": action_name,
                    "fit": evaluation.get("fit"),
                    "error_db": evaluation.get("error_db"),
                    "thought": step_thought,
                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                    "error_code": llm_error_code,
                },
            )
            break

        action_name = llm_tool_name if use_llm else "numeric_update"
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
                "error_code": llm_error_code,
            }
        )
        profile = next_profile

        step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
        if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
            time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
            step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
        history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)

        emit_event_fn(
            event_type="upload_tune_step",
            request_id=request_id,
            trace_id=trace_id,
            payload={
                "step": step,
                "action": action_name,
                "fit": evaluation.get("fit"),
                "error_db": evaluation.get("error_db"),
                "thought": step_thought,
                "llm_used": step_llm_used,
                "step_elapsed_ms": round(step_elapsed_ms, 2),
                "error_code": llm_error_code,
            },
        )

    total_elapsed_ms = (time.perf_counter() - started_at) * 1000.0
    emit_event_fn(
        event_type="upload_tune_completed",
        request_id=request_id,
        trace_id=trace_id,
        payload={
            "steps": len(history),
            "fit": final_evaluation.get("fit") if final_evaluation else None,
            "total_elapsed_ms": round(total_elapsed_ms, 2),
        },
    )

    return {
        "applied_audio": applied,
        "profile": profile,
        "history": history,
        "actions": actions,
        "final_features": final_features,
        "final_evaluation": final_evaluation,
        "steps": steps,
        "step_min_ms": step_min_ms,
        "total_elapsed_ms": total_elapsed_ms,
    }
