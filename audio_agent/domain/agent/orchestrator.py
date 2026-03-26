from __future__ import annotations

import time
from typing import Any, Callable

import numpy as np

from .stages import (
    finalize_run,
    init_runtime,
    stage_commit_or_stop,
    stage_evaluate_and_track,
    stage_select_strategy_and_candidate,
    stage_try_early_stop,
)


def run_agent_tuning_core(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    style_id: str,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    initial_profile: dict[str, float] | None,
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
    user_prompt: str | None = None,
) -> dict[str, Any]:
    """执行音频 Agent 调参主循环。"""

    # 初始化运行态：裁剪步数、建立初始 profile、做基线评估并准备计数器
    runtime = init_runtime(
        audio_data=audio_data,
        samplerate=samplerate,
        target_center=target_center,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        use_llm=use_llm,
        request_api_key=request_api_key,
        initial_profile=initial_profile,
        default_profile_fn=default_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
    )

    for step in range(1, runtime.steps + 1):
        # 单步起始时间：用于 step_elapsed_ms 统计与最小时长控制
        step_started_at = time.perf_counter()

        # 1) 评估当前 profile，并把事实快照写入 history
        step_state = stage_evaluate_and_track(
            step=step,
            audio_data=audio_data,
            samplerate=samplerate,
            target_center=target_center,
            profile=runtime.profile,
            history=runtime.history,
            best=runtime.best,
            counters=runtime.counters,
            apply_profile_fn=apply_profile_fn,
            extract_features_fn=extract_features_fn,
            evaluate_step_fn=evaluate_step_fn,
            user_prompt=user_prompt,
        )
        runtime.applied = step_state["applied"]
        features = step_state["features"]
        evaluation = step_state["evaluation"]
        combined_score = step_state["combined_score"]
        runtime.final_features = features
        runtime.final_evaluation = evaluation

        # 2) 早停判断：达标/稳定或连续无改进时直接结束
        maybe_stop = stage_try_early_stop(
            step=step,
            combined_score=combined_score,
            evaluation=evaluation,
            counters=runtime.counters,
            actions=runtime.actions,
            history=runtime.history,
            step_started_at=step_started_at,
            step_min_ms=runtime.step_min_ms,
            domain_events=runtime.domain_events,
        )
        if maybe_stop is not None:
            runtime.stop_reason = maybe_stop
            break

        # 3) 选择下一步策略：LLM 优先，失败或冷却时回退 numeric
        decision_candidate = stage_select_strategy_and_candidate(
            style_id=style_id,
            target_center=target_center,
            request_api_key=request_api_key,
            llm_enabled=runtime.llm_enabled,
            llm_invalid_error_codes=runtime.llm_invalid_error_codes,
            counters=runtime.counters,
            profile=runtime.profile,
            features=features,
            evaluation=evaluation,
            history=runtime.history,
            numeric_step_fn=numeric_step_fn,
            llm_step_fn=llm_step_fn,
            user_prompt=user_prompt,
        )

        # 4) 提交决策：更新 profile，或在 finish/收敛/触顶时停止
        commit_result = stage_commit_or_stop(
            step=step,
            llm_enabled=runtime.llm_enabled,
            target_center=target_center,
            profile=runtime.profile,
            features=features,
            evaluation=evaluation,
            combined_score=combined_score,
            step_started_at=step_started_at,
            step_min_ms=runtime.step_min_ms,
            history=runtime.history,
            actions=runtime.actions,
            domain_events=runtime.domain_events,
            counters=runtime.counters,
            numeric_step_fn=numeric_step_fn,
            decision_candidate=decision_candidate,
        )
        runtime.profile = commit_result["profile"]
        if commit_result["stopped"]:
            runtime.stop_reason = commit_result["stop_reason"]
            break

    # 汇总输出：含最终结果、调试轨迹与事件
    return finalize_run(runtime)
