# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/agent/tuning/flow.py
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass
from typing import Any, Callable

import numpy as np


JsonDict = dict[str, Any]


@dataclass(frozen=True)
class AudioTuneFlowSpans:
    """执行 `AudioTuneFlowSpans` 相关逻辑。自动生成注释，请校验并补充。
    """
    root: str
    upload_read: str
    audio_decode: str
    prompt_resolve_style: str
    orchestrator_run: str
    response_build: str
    auto_judge_inspect: str
    auto_judge_degraded: str


    return out.get("auto_judge") if isinstance(out, dict) else None
    """执行 `_extract_auto_judge` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        out (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


def _emit_auto_judge_inspect(
    *,
    auto_judge: dict[str, Any],
    request_id: str,
    trace_id: str,
    spans: AudioTuneFlowSpans,
    trace_emit_fn: Callable[..., None],
) -> None:
    """执行 `_emit_auto_judge_inspect` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    trace_emit_fn(
        request_id=request_id,
        trace_id=trace_id,
        root_span=spans.root,
        span=spans.auto_judge_inspect,
        parent_span=spans.root,
        stage="summary",
        status="ok",
        kind="summary",
        fields={
            "enabled": bool(auto_judge.get("enabled")),
            "ok": bool(auto_judge.get("ok")),
            "error_code": str(auto_judge.get("error_code") or ""),
            "reason": str(auto_judge.get("reason") or ""),
        },
        io={
            "out": {
                "auto_judge": {
                    "enabled": bool(auto_judge.get("enabled")),
                    "ok": bool(auto_judge.get("ok")),
                    "error_code": str(auto_judge.get("error_code") or ""),
                    "reason": str(auto_judge.get("reason") or ""),
                    "error_detail": str(auto_judge.get("error_detail") or ""),
                    "provider_error": str(auto_judge.get("provider_error") or ""),
                }
            }
        },
    )


def _emit_auto_judge_degraded(
    *,
    error_code: str,
    reason: str,
    message: str,
    request_id: str,
    trace_id: str,
    spans: AudioTuneFlowSpans,
    trace_emit_fn: Callable[..., None],
) -> None:
    """执行 `_emit_auto_judge_degraded` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        None: 无返回值。
    """
    trace_emit_fn(
        request_id=request_id,
        trace_id=trace_id,
        root_span=spans.root,
        span=spans.auto_judge_degraded,
        parent_span=spans.root,
        stage="summary",
        status="ok",
        kind="summary",
        fields={
            "error_code": error_code,
            "reason": reason,
        },
        io={
            "out": {
                "degraded": True,
                "continue_main_tune": True,
                "message": message,
            }
        },
    )


def run_audio_tune(
    *,
    upload_file: Any,
    mode: str,
    max_steps: int,
    min_step_ms: int,
    prompt: str,
    use_llm: str,
    llm_api_key: str,
    request_id: str,
    trace_id: str,
    logger: Any,
    read_upload_bytes_fn: Callable[[Any], bytes],
    decode_audio_bytes_fn: Callable[[bytes], tuple[np.ndarray, int]],
    resolve_style_and_target_fn: Callable[..., tuple[dict[str, Any], str, float]],
    maybe_load_env_file_fn: Callable[[], None],
    env_int_fn: Callable[[str, int, int, int], int],
    run_orchestrator_fn: Callable[..., dict[str, Any]],
    build_agent_tune_success_out_fn: Callable[..., JsonDict],
    apply_auto_judge_fn: Callable[..., None],
    auto_judge_rank_fn: Callable[[dict[str, Any] | None], tuple[int, float, float]],
    build_iteration_entry_fn: Callable[..., JsonDict],
    refine_with_cognition_fn: Callable[..., tuple[Any, str, JsonDict]],
    make_ab_judge_result_fn: Callable[..., JsonDict],
    notify_fn: Callable[[JsonDict], None],
    build_error_out_fn: Callable[..., JsonDict],
    trace_span_fn: Callable[..., Any],
    trace_emit_fn: Callable[..., None],
    log_info_fn: Callable[..., None],
    log_warning_fn: Callable[..., None],
    spans: AudioTuneFlowSpans,
) -> JsonDict:
    """运行audio tune。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    started = time.perf_counter()
    requested_mode = str(mode or "agent")
    resolved_mode = "agent"

    log_info_fn(
        "run_audio_tune_enter request_id=%s trace_id=%s mode=%s "
        "max_steps=%s min_step_ms=%s prompt_len=%s use_llm=%s "
        "llm_api_key_present=%s",
        request_id,
        trace_id,
        requested_mode,
        max_steps,
        min_step_ms,
        len(str(prompt or "").strip()),
        use_llm,
        bool(str(llm_api_key or "").strip()),
    )

    with trace_span_fn(
        request_id=request_id,
        trace_id=trace_id,
        root_span=spans.root,
        span=spans.root,
        kind="service",
        io_in={
            "filename": getattr(upload_file, "filename", "upload.wav"),
            "requested_mode": requested_mode,
            "max_steps": max_steps,
            "min_step_ms": min_step_ms,
            "prompt_len": len(str(prompt or "").strip()),
            "use_llm": use_llm,
            "llm_api_key_present": bool(str(llm_api_key or "").strip()),
        },
    ):
        try:
            with trace_span_fn(
                request_id=request_id,
                trace_id=trace_id,
                root_span=spans.root,
                span=spans.upload_read,
                parent_span=spans.root,
                kind="io",
            ):
                raw = read_upload_bytes_fn(upload_file)
            log_info_fn("run_audio_tune_upload_read_ok bytes=%s", len(raw))
        except Exception as exc:
            logger.exception("run_audio_tune.upload_read_failed")
            return build_error_out_fn(
                request_id=request_id,
                trace_id=trace_id,
                code="upload_read_failed",
                message=str(exc),
            )

        if not raw:
            logger.error("run_audio_tune.empty_upload")
            return build_error_out_fn(
                request_id=request_id,
                trace_id=trace_id,
                code="empty_upload",
                message="uploaded file is empty",
            )

        try:
            with trace_span_fn(
                request_id=request_id,
                trace_id=trace_id,
                root_span=spans.root,
                span=spans.audio_decode,
                parent_span=spans.root,
                kind="io",
                io_in={"raw_bytes_len": len(raw)},
            ):
                audio, sr = decode_audio_bytes_fn(raw)
            log_info_fn(
                "run_audio_tune_audio_decode_ok samplerate=%s samples=%s",
                sr,
                int(np.asarray(audio).size),
            )
        except Exception as exc:
            logger.exception("run_audio_tune.audio_decode_failed")
            return build_error_out_fn(
                request_id=request_id,
                trace_id=trace_id,
                code="audio_decode_failed",
                message=str(exc),
            )

        prompt_text = str(prompt or "").strip()
        with trace_span_fn(
            request_id=request_id,
            trace_id=trace_id,
            root_span=spans.root,
            span=spans.prompt_resolve_style,
            parent_span=spans.root,
            kind="compute",
            io_in={"prompt_len": len(prompt_text)},
        ):
            parsed_prompt, style_id, target_center = resolve_style_and_target_fn(
                prompt_text=prompt_text,
                llm_api_key=llm_api_key,
            )
        log_info_fn(
            "run_audio_tune_style_resolved style_id=%s target_center=%s",
            style_id,
            target_center,
        )

        llm_enabled = str(use_llm or "true").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        maybe_load_env_file_fn()
        api_key_for_step = str(llm_api_key or "").strip() or os.environ.get(
            "LLM_API_KEY", ""
        )
        log_info_fn(
            "run_audio_tune_llm_flags llm_enabled=%s api_key_present=%s",
            llm_enabled,
            bool(api_key_for_step),
        )

        max_rounds = env_int_fn("AUTO_TUNE_MAX_ROUNDS", 3, 1, 6)
        selected_out: JsonDict | None = None
        last_out: JsonDict | None = None
        selected_round = 1
        selected_rank = (-1, float("-inf"), 0.0)
        next_profile_seed: dict[str, float] | None = None
        refinement_note = ""
        refinement_cognition: JsonDict = {}
        iteration_history: list[JsonDict] = []
        total_elapsed = (time.perf_counter() - started) * 1000.0

        for round_index in range(1, max_rounds + 1):
            round_started = time.perf_counter()
            try:
                with trace_span_fn(
                    request_id=request_id,
                    trace_id=trace_id,
                    root_span=spans.root,
                    span=spans.orchestrator_run,
                    parent_span=spans.root,
                    kind="compute",
                    io_in={
                        "style_id": style_id,
                        "target_center_db": target_center,
                        "samplerate": sr,
                        "samples": int(np.asarray(audio).size),
                        "llm_enabled": llm_enabled,
                        "round": round_index,
                        "max_rounds": max_rounds,
                        "seeded": bool(next_profile_seed),
                    },
                ):
                    result = run_orchestrator_fn(
                        audio=audio,
                        sr=sr,
                        prompt_text=prompt_text,
                        parsed_prompt=parsed_prompt,
                        prompt_feedback=refinement_note,
                        style_id=style_id,
                        target_center=target_center,
                        max_steps=int(max_steps),
                        min_step_ms=int(min_step_ms),
                        llm_enabled=llm_enabled,
                        api_key_for_step=api_key_for_step,
                        request_id=request_id,
                        trace_id=trace_id,
                        filename=getattr(
                            upload_file,
                            "filename",
                            "upload.wav",
                        ),
                        initial_profile=next_profile_seed,
                    )
                log_info_fn(
                    "run_audio_tune_orchestrator_ok round=%s result_keys=%s",
                    round_index,
                    (
                        list(result.keys())
                        if isinstance(result, dict)
                        else type(result).__name__
                    ),
                )
            except Exception as exc:
                logger.exception("run_audio_tune.orchestrator_failed")
                return build_error_out_fn(
                    request_id=request_id,
                    trace_id=trace_id,
                    code="orchestrator_failed",
                    message=str(exc),
                )

            round_elapsed = (time.perf_counter() - round_started) * 1000.0
            total_elapsed = (time.perf_counter() - started) * 1000.0
            with trace_span_fn(
                request_id=request_id,
                trace_id=trace_id,
                root_span=spans.root,
                span=spans.response_build,
                parent_span=spans.root,
                kind="compute",
            ):
                out = build_agent_tune_success_out_fn(
                    result=result,
                    sr=sr,
                    request_id=request_id,
                    trace_id=trace_id,
                    requested_mode=requested_mode,
                    resolved_mode=resolved_mode,
                    llm_enabled=llm_enabled,
                    api_key_for_step=api_key_for_step,
                    prompt_text=prompt_text,
                    parsed_prompt=parsed_prompt,
                    style_id=style_id,
                    target_center=target_center,
                    max_steps=int(max_steps),
                    min_step_ms=int(min_step_ms),
                    total_elapsed=float(total_elapsed),
                )

            if isinstance(out, dict):
                apply_auto_judge_fn(
                    out=out,
                    prompt_text=prompt_text,
                    raw=raw,
                    upload_file=upload_file,
                    api_key_for_step=api_key_for_step,
                    request_id=request_id,
                    trace_id=trace_id,
                    make_ab_judge_result_fn=make_ab_judge_result_fn,
                    notify_fn=notify_fn,
                    err_builder=build_error_out_fn,
                )
                out["iteration_round"] = round_index

            last_out = out
            auto_judge = _extract_auto_judge(out)
            iteration_history.append(
                build_iteration_entry_fn(
                    round_index=round_index,
                    round_elapsed_ms=round_elapsed,
                    profile_seed=next_profile_seed,
                    refinement_note=refinement_note,
                    out=out,
                    cognition=refinement_cognition,
                )
            )

            rank = auto_judge_rank_fn(
                auto_judge if isinstance(auto_judge, dict) else None
            )
            if selected_out is None or rank > selected_rank:
                selected_out = out
                selected_round = round_index
                selected_rank = rank

            if isinstance(auto_judge, dict) and auto_judge.get("ok") is True:
                winner = str(auto_judge.get("winner") or "").strip().lower()
                if winner == "after":
                    log_info_fn(
                        "run_audio_tune_iteration_stop " "round=%s reason=after_better",
                        round_index,
                    )
                    break

            next_profile_seed, refinement_note, refinement_cognition = (
                refine_with_cognition_fn(
                    current_profile=(out.get("tuning_profile") or {}),
                    auto_judge=(auto_judge if isinstance(auto_judge, dict) else None),
                    prompt_text=prompt_text,
                )
            )
            if next_profile_seed is None:
                log_info_fn(
                    "run_audio_tune_iteration_stop round=%s reason=%s",
                    round_index,
                    refinement_note,
                )
                break

        out = (
            selected_out
            or last_out
            or build_error_out_fn(
                request_id=request_id,
                trace_id=trace_id,
                code="tune_iteration_failed",
                message="iteration did not produce output",
            )
        )

        if isinstance(out, dict):
            total_elapsed = (time.perf_counter() - started) * 1000.0
            out["total_elapsed_ms"] = round(float(total_elapsed), 2)
            out["iteration_count"] = len(iteration_history)
            out["final_selected_round"] = int(selected_round)
            out["iteration_history"] = iteration_history
            if iteration_history and selected_round <= len(iteration_history):
                selected_item = iteration_history[selected_round - 1]
                out["agent_cognition"] = dict(selected_item.get("cognition") or {})
            if isinstance(out.get("agent_debug"), dict):
                out["agent_debug"]["outer_rounds"] = len(iteration_history)
                out["agent_debug"]["selected_round"] = int(selected_round)

        log_info_fn(
            "run_audio_tune_out_built ok=%s mode=%s keys=%s",
            bool(out.get("ok")) if isinstance(out, dict) else None,
            out.get("mode") if isinstance(out, dict) else None,
            list(out.keys()) if isinstance(out, dict) else type(out).__name__,
        )

        auto_judge = _extract_auto_judge(out)
        log_info_fn(
            "run_audio_tune_auto_judge_raw type=%s value=%s",
            type(auto_judge).__name__,
            json.dumps(auto_judge, ensure_ascii=False, default=str),
        )

        if isinstance(auto_judge, dict):
            log_info_fn(
                "run_audio_tune_auto_judge_fields "
                "enabled=%s ok=%s error_code=%s reason=%s",
                bool(auto_judge.get("enabled")),
                bool(auto_judge.get("ok")),
                str(auto_judge.get("error_code") or ""),
                str(auto_judge.get("reason") or ""),
            )
            _emit_auto_judge_inspect(
                auto_judge=auto_judge,
                request_id=request_id,
                trace_id=trace_id,
                spans=spans,
                trace_emit_fn=trace_emit_fn,
            )

        if (
            isinstance(auto_judge, dict)
            and auto_judge.get("enabled")
            and not auto_judge.get("ok")
        ):
            raw_error_code = str(
                auto_judge.get("error_code") or "ab_judge_failed"
            ).strip()
            reason = str(auto_judge.get("reason") or "ab_judge_failed").strip()

            if (
                raw_error_code == "ab_judge_unknown"
                and reason == "ab_judge_missing_result"
            ):
                error_code = "ab_judge_failed"
            else:
                error_code = raw_error_code or "ab_judge_failed"

            error_detail = str(auto_judge.get("error_detail") or "").strip()
            provider_error = str(auto_judge.get("provider_error") or "").strip()
            if not error_detail and reason == "ab_judge_missing_result":
                error_detail = "auto_judge result missing from response"

            message = f"ab_judge_failed: reason={reason}"
            if error_detail:
                message += f" | detail={error_detail}"
            if provider_error:
                message += f" | provider_error={provider_error}"

            log_info_fn(
                "run_audio_tune_auto_judge_decision error_code=%s "
                "reason=%s detail=%s provider_error=%s",
                error_code,
                reason,
                error_detail,
                provider_error,
            )
            log_warning_fn(
                "auto_judge_failed_degraded error_code=%s "
                "reason=%s error_detail=%s provider_error=%s",
                error_code,
                reason,
                error_detail,
                provider_error,
            )
            _emit_auto_judge_degraded(
                error_code=error_code,
                reason=reason,
                message=message,
                request_id=request_id,
                trace_id=trace_id,
                spans=spans,
                trace_emit_fn=trace_emit_fn,
            )

        trace_emit_fn(
            request_id=request_id,
            trace_id=trace_id,
            root_span=spans.root,
            span=spans.root,
            stage="summary",
            status="ok",
            kind="summary",
            io={
                "out": {
                    "ok": bool(out.get("ok")),
                    "mode": out.get("mode"),
                    "history_len": len(out.get("history") or []),
                    "actions_len": len(out.get("actions") or []),
                    "best_step": out.get("best_step"),
                    "best_score": out.get("best_score"),
                    "stop_reason": out.get("stop_reason"),
                    "total_elapsed_ms": round(float(total_elapsed), 2),
                }
            },
        )

        log_info_fn(
            "run_audio_tune_exit ok=%s total_elapsed_ms=%.2f",
            bool(out.get("ok")) if isinstance(out, dict) else None,
            float(total_elapsed),
        )
        return out


__all__ = [
    "JsonDict",
    "AudioTuneFlowSpans",
    "_extract_auto_judge",
    "_emit_auto_judge_inspect",
    "_emit_auto_judge_degraded",
    "run_audio_tune",
]
