from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
import logging
import numpy as np
import time


logger = logging.getLogger(__name__)


# ============================================================
# Agent Orchestrator 架构图（ASCII）
# ============================================================
#
#                  +---------------------------+
#                  |   run_agent_tuning_core  |
#                  |   (L5 编排入口)          |
#                  +-------------+-------------+
#                                |
#                                v
#                  +---------------------------+
#                  |      _init_runtime        |
#                  |      (L3 初始化)          |
#                  +-------------+-------------+
#                                |
#                                v
#                ┌─────────────────────────────────┐
#                │ for step in [1..N] 迭代主循环   │
#                └─────────────────────────────────┘
#                                |
#                                v
#           +-----------------------------------------------+
#           | _stage_evaluate_and_track                     |
#           | Observe + Evaluate + Track                    |
#           | - apply_profile                               |
#           | - extract_features                            |
#           | - evaluate_step                               |
#           | - update best/counters/history                |
#           +-------------------+---------------------------+
#                               |
#                               v
#           +-----------------------------------------------+
#           | _stage_try_early_stop                         |
#           | Policy Gate 1                                 |
#           | - fit 达标稳定?                               |
#           | - 连续无改进?                                  |
#           +-------------------+---------------------------+
#                               | stop? yes -> break
#                               v no
#           +-----------------------------------------------+
#           | _stage_decide_next_profile                    |
#           | Policy Gate 2 + Safety                        |
#           | └─ _select_next_profile                       |
#           |    - LLM (正常)                               |
#           |    - LLM 异常回退 numeric                     |
#           |    - cooldown 中直接 numeric                  |
#           +-------------------+---------------------------+
#                               |
#                               v
#           +-----------------------------------------------+
#           | _stage_apply_decision                         |
#           | Act                                           |
#           | - finish 停止                                  |
#           | - 无变化收敛/极限停止                           |
#           | - 首步无变化强制 numeric                        |
#           | - 正常更新 profile                             |
#           +-------------------+---------------------------+
#                               | stopped? yes -> break
#                               v no
#                           next loop
#
#                                |
#                                v
#                  +---------------------------+
#                  |      _finalize_run        |
#                  |      (回滚最佳 + 完成事件) |
#                  +-------------+-------------+
#                                |
#                                v
#                           return result
#
# ============================================================
# 分层说明
# ============================================================
# L0 数据层:
#   - BestState / CounterState / RuntimeState
#
# L1 基础能力层:
#   - _to_float / _compute_combined_score / _relative_improve
#   - _profile_changed_significantly / _call_numeric_step_compat
#   - _ensure_thought / _compute_step_elapsed_ms
#
# L2 可观测性层:
#   - _collect_upload_tune_step_event / _finalize_step_and_collect_event
#
# L3 策略与控制层:
#   - _early_stop_decision / _stop_iteration
#   - _init_runtime / _evaluate_current_step / _update_best_and_counters / _append_history
#
# L4 Agent Pipeline 阶段层:
#   - _stage_evaluate_and_track   (Observe + Evaluate)
#   - _stage_try_early_stop       (Policy Gate 1)
#   - _select_next_profile        (Plan)
#   - _stage_decide_next_profile  (Policy Gate 2 / Safety)
#   - _stage_apply_decision       (Act)
#   - _finalize_run               (Finalize)
#
# L5 对外编排入口:
#   - run_agent_tuning_core
#
# 整体循环可理解为 OODA:
#   Observe -> Orient/Evaluate -> Decide -> Act -> (next step)


@dataclass
class BestState:
    # 当前已发现的最佳综合分（越小越好），初始化为正无穷
    score: float = float("inf")
    # 最佳结果出现的步骤编号（从 1 开始；0 表示尚未产生有效步骤）
    step: int = 0
    # 最佳结果对应的参数画像（profile）
    profile: dict[str, float] = field(default_factory=dict)
    # 最佳结果对应的特征提取结果
    features: dict[str, Any] | None = None
    # 最佳结果对应的评估结果（如 fit / error_db）
    evaluation: dict[str, Any] | None = None
    # 最佳结果对应的处理后音频，便于结束时回滚
    applied: np.ndarray | None = None


@dataclass
class CounterState:
    # 连续“未改进”步数计数
    no_improve_count: int = 0
    # 在 fit=good 条件下，小波动（改进比例很小）计数
    good_small_fluct_count: int = 0
    # LLM 无效返回（解析失败/工具错误等）累计计数
    llm_invalid_count: int = 0
    # 首步 LLM 无变化后被迫走 numeric 的次数计数
    forced_numeric_count: int = 0
    # LLM 冷却剩余步数（>0 时禁用 LLM，走数值策略）
    llm_cooldown_left: int = 0


@dataclass
class RuntimeState:
    # 实际迭代总步数上限（经过 clamp 后）
    steps: int
    # 每步最小耗时毫秒（用于节流、观察体验）
    step_min_ms: int
    # 当前 profile（每步可能更新）
    profile: dict[str, float]
    # 历史记录（每一步的 profile/features/evaluation/action 辅助信息）
    history: list[dict[str, Any]]
    # 动作记录（每步做了什么决策）
    actions: list[dict[str, Any]]
    # 领域事件列表（供上层上传/埋点）
    domain_events: list[dict[str, Any]]
    # 当前最后一次应用后的音频
    applied: np.ndarray
    # 当前最后一次特征
    final_features: dict[str, Any]
    # 当前最后一次评估
    final_evaluation: dict[str, Any]
    # 整个调参流程开始时间（perf_counter）
    started_at: float
    # 是否启用 LLM（由 use_llm + api_key 是否有效共同决定）
    llm_enabled: bool
    # 最佳状态快照
    best: BestState
    # 运行中的计数器状态
    counters: CounterState
    # 被视作“LLM 无效输出”的错误码集合
    llm_invalid_error_codes: set[str]
    # 停止原因（默认 max_steps_reached）
    stop_reason: str = "max_steps_reached"


def _to_float(value: Any) -> float | None:
    # 尝试把任意值安全转成 float；失败或非有限值返回 None
    try:
        v = float(value)
    except Exception:
        return None
    if not np.isfinite(v):
        return None
    return v


def _compute_combined_score(
    *,
    features: dict[str, Any],
    evaluation: dict[str, Any],
    target_center: float,
) -> float:
    # 综合评分权重：响度误差为主、动态范围次之、峰值削顶惩罚较大
    w_loudness = 1.0
    w_dynamic = 0.4
    w_peak = 8.0

    # 从特征里取值（容错转换）
    rms_db = _to_float(features.get("avg_rms_db"))
    peak_db = _to_float(features.get("peak_db"))
    dynamic_span_db = _to_float(features.get("dynamic_span_db"))

    # 优先使用评估给出的 error_db；没有就用 target - rms 估算；再不行给较大默认误差
    error_db = _to_float(evaluation.get("error_db"))
    if error_db is None:
        if rms_db is not None:
            error_db = float(target_center) - rms_db
        else:
            error_db = 60.0

    # 响度项：绝对误差
    loudness_term = abs(float(error_db))

    # 动态项：仅当动态范围超过 18dB 才开始惩罚
    dynamic_term = 0.0
    if dynamic_span_db is not None and dynamic_span_db > 18.0:
        dynamic_term = dynamic_span_db - 18.0

    # 峰值项：仅当峰值高于 -1dBFS 才惩罚（越接近/超过 0 越危险）
    peak_term = 0.0
    if peak_db is not None and peak_db > -1.0:
        peak_term = peak_db + 1.0

    # 线性加权求和，分数越低表示越接近目标且失真风险更小
    score = w_loudness * loudness_term + w_dynamic * dynamic_term + w_peak * peak_term
    return float(score)


def _relative_improve(prev_best: float, current: float) -> float:
    # 计算相对改进比例：(prev_best - current) / |prev_best|
    # 若 prev_best 非有限（例如初始 inf），视作“有改进”返回 1.0
    if not np.isfinite(prev_best):
        return 1.0
    denom = max(abs(prev_best), 1e-9)
    return (prev_best - current) / denom


def _profile_changed_significantly(
    old_profile: dict[str, Any],
    new_profile: dict[str, Any],
    *,
    eps_gain_db: float = 0.05,
    eps_ratio: float = 0.02,
    eps_threshold_db: float = 0.05,
    eps_eq_db: float = 0.03,
) -> bool:
    # 判断 profile 是否“有意义地变化”，用于避免微小数值抖动触发无效迭代
    def _f(d: dict[str, Any], k: str, default: float) -> float:
        try:
            return float(d.get(k, default))
        except Exception:
            return float(default)

    if (
        abs(_f(new_profile, "gain_db", 0.0) - _f(old_profile, "gain_db", 0.0))
        > eps_gain_db
    ):
        return True
    if (
        abs(
            _f(new_profile, "compressor_ratio", 2.0)
            - _f(old_profile, "compressor_ratio", 2.0)
        )
        > eps_ratio
    ):
        return True
    if (
        abs(
            _f(new_profile, "compressor_threshold_db", -18.0)
            - _f(old_profile, "compressor_threshold_db", -18.0)
        )
        > eps_threshold_db
    ):
        return True
    if (
        abs(_f(new_profile, "eq_low_db", 0.0) - _f(old_profile, "eq_low_db", 0.0))
        > eps_eq_db
    ):
        return True
    if (
        abs(
            _f(new_profile, "eq_presence_db", 0.0)
            - _f(old_profile, "eq_presence_db", 0.0)
        )
        > eps_eq_db
    ):
        return True
    return False


def _call_numeric_step_compat(
    numeric_step_fn: Callable[..., dict[str, float]],
    profile: dict[str, float],
    features: dict[str, Any],
    target_center: float,
    history: list[dict[str, Any]],
) -> dict[str, float]:
    # 兼容旧版 numeric_step_fn：优先传 history，若函数签名不支持则降级不传
    try:
        return numeric_step_fn(profile, features, target_center, history=history)
    except TypeError as e:
        msg = str(e)
        if "unexpected keyword argument 'history'" in msg:
            return numeric_step_fn(profile, features, target_center)
        raise


def _ensure_thought(thought: Any, *, llm_used: bool, llm_tool_name: str) -> str:
    # 统一补全 thought，保证每步都有可读解释文本
    t = ""
    if thought is not None:
        t = str(thought).strip()
    if t:
        return t
    if llm_used:
        return f"LLM 未返回推理过程，已按工具 {llm_tool_name} 执行。"
    return "数值公式调参。"


def _compute_step_elapsed_ms(step_started_at: float, step_min_ms: int) -> float:
    # 计算单步耗时；若不足最小步时则 sleep 补足，保证前端体验/节流一致
    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
        time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
        step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    return round(step_elapsed_ms, 2)


def _collect_upload_tune_step_event(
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
    # 组装并记录“单步完成”领域事件，供上层统一上报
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


def _finalize_step_and_collect_event(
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
    # 统一收口：写入历史中的耗时/thought/llm_used，并发送 step 事件
    step_elapsed_ms = _compute_step_elapsed_ms(step_started_at, step_min_ms)
    history[-1]["step_elapsed_ms"] = step_elapsed_ms
    history[-1]["thought"] = thought
    if llm_used is not None:
        history[-1]["llm_used"] = bool(llm_used)

    _collect_upload_tune_step_event(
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


def _stop_iteration(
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
    # 统一停止流程：记录 action + 收尾当前步 + 返回停止原因
    action_item: dict[str, Any] = {
        "step": step,
        "action": action_name,
        "reason": reason,
        "combined_score": round(float(combined_score), 4),
    }
    if extra_action_fields:
        action_item.update(extra_action_fields)
    actions.append(action_item)

    _finalize_step_and_collect_event(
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


def _early_stop_decision(
    *,
    evaluation: dict[str, Any],
    good_small_fluct_count: int,
    no_improve_count: int,
) -> tuple[str, str, str] | None:
    # 提前停止策略：
    # 1) fit=good 且稳定波动 -> 早停
    # 2) 连续多步无改进 -> 早停并后续回滚最佳点
    if evaluation.get("fit") == "good":
        if good_small_fluct_count >= 1:
            return (
                "stop_early_good_stable",
                "early_stop_good_stable",
                "拟合已达标且分数波动很小，提前停止。",
            )
        return (
            "stop_fit_good",
            "fit_reached",
            "当前拟合已达标，停止迭代。",
        )

    if no_improve_count >= 3:
        return (
            "stop_early_no_improve",
            "early_stop_no_improve",
            "连续多轮无明显改进，提前停止并回滚最佳步。",
        )

    return None


def _init_runtime(
    *,
    audio_data: np.ndarray,
    samplerate: int,
    target_center: float,
    max_steps: int,
    min_step_ms: int,
    use_llm: bool,
    request_api_key: str,
    default_profile_fn: Callable[[], dict[str, float]],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
) -> RuntimeState:
    # 对外部参数做边界约束，避免异常配置导致执行不可控
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    # 初始化 profile / 记录容器
    profile = default_profile_fn()
    history: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    domain_events: list[dict[str, Any]] = []

    # 起始音频与初始特征评估（未应用任何新策略）
    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    # LLM 开关：必须 use_llm=True 且 api_key 非空白
    llm_enabled = bool(use_llm and str(request_api_key or "").strip())

    # 初始化最佳状态（score=inf，后续第一步必然可刷新）
    best = BestState(
        score=float("inf"),
        step=0,
        profile=dict(profile),
        features=None,
        evaluation=None,
        applied=applied.copy(),
    )

    counters = CounterState()

    # 会触发“LLM 无效计数/冷却”的错误码白名单
    llm_invalid_error_codes = {
        "llm_invalid_tool_name",
        "llm_invalid_tool_args",
        "llm_parse_failed",
    }

    # 流程开始事件
    domain_events.append(
        {
            "event_type": "upload_tune_started",
            "payload": {
                "mode": "agent",
                "max_steps": steps,
                "samplerate": int(samplerate),
                "samples": int(np.asarray(audio_data).size),
            },
        }
    )

    return RuntimeState(
        steps=steps,
        step_min_ms=step_min_ms,
        profile=profile,
        history=history,
        actions=actions,
        domain_events=domain_events,
        applied=applied,
        final_features=final_features,
        final_evaluation=final_evaluation,
        started_at=started_at,
        llm_enabled=llm_enabled,
        best=best,
        counters=counters,
        llm_invalid_error_codes=llm_invalid_error_codes,
        stop_reason="max_steps_reached",
    )


def _evaluate_current_step(
    *,
    audio_data: np.ndarray,
    profile: dict[str, float],
    samplerate: int,
    target_center: float,
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
) -> tuple[np.ndarray, dict[str, Any], dict[str, Any], float]:
    # 单步核心评估链路：应用参数 -> 提特征 -> 做评估 -> 算综合分
    applied = apply_profile_fn(audio_data, profile)
    features = extract_features_fn(applied, samplerate)
    evaluation = evaluate_step_fn(features, target_center)
    combined_score = _compute_combined_score(
        features=features, evaluation=evaluation, target_center=target_center
    )
    return applied, features, evaluation, combined_score


def _update_best_and_counters(
    *,
    step: int,
    profile: dict[str, float],
    applied: np.ndarray,
    features: dict[str, Any],
    evaluation: dict[str, Any],
    combined_score: float,
    best: BestState,
    counters: CounterState,
) -> None:
    # 刷新最佳点 + 维护“无改进/小波动”计数器
    prev_best = best.score
    improved = combined_score < best.score
    improve_ratio = _relative_improve(prev_best, combined_score)

    if improved:
        best.score = combined_score
        best.step = step
        best.profile = dict(profile)
        best.features = features
        best.evaluation = evaluation
        best.applied = applied.copy()
        counters.no_improve_count = 0
    else:
        counters.no_improve_count += 1

    # 仅在 fit=good 时统计小波动，用于“达标稳定”早停
    if evaluation.get("fit") == "good":
        if abs(improve_ratio) < 0.01:
            counters.good_small_fluct_count += 1
        else:
            counters.good_small_fluct_count = 0
    else:
        counters.good_small_fluct_count = 0


def _append_history(
    *,
    history: list[dict[str, Any]],
    step: int,
    profile: dict[str, float],
    features: dict[str, Any],
    evaluation: dict[str, Any],
    combined_score: float,
    best_score: float,
    best_step: int,
) -> None:
    # 将当前步快照写入 history，thought/耗时稍后在决策收口阶段补齐
    history.append(
        {
            "step": step,
            "profile": dict(profile),
            "features": features,
            "evaluation": evaluation,
            "combined_score": round(float(combined_score), 4),
            "thought": "",
            "llm_used": False,
            "step_elapsed_ms": 0.0,
            "best_score_so_far": round(float(best_score), 4),
            "best_step_so_far": int(best_step),
        }
    )


def _stage_evaluate_and_track(
    *,
    step: int,
    audio_data: np.ndarray,
    samplerate: int,
    target_center: float,
    profile: dict[str, float],
    history: list[dict[str, Any]],
    best: BestState,
    counters: CounterState,
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
) -> dict[str, Any]:
    # 阶段 1：Observe + Evaluate + Track
    applied, features, evaluation, combined_score = _evaluate_current_step(
        audio_data=audio_data,
        profile=profile,
        samplerate=samplerate,
        target_center=target_center,
        apply_profile_fn=apply_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
    )

    _update_best_and_counters(
        step=step,
        profile=profile,
        applied=applied,
        features=features,
        evaluation=evaluation,
        combined_score=combined_score,
        best=best,
        counters=counters,
    )

    _append_history(
        history=history,
        step=step,
        profile=profile,
        features=features,
        evaluation=evaluation,
        combined_score=combined_score,
        best_score=best.score,
        best_step=best.step,
    )

    return {
        "applied": applied,
        "features": features,
        "evaluation": evaluation,
        "combined_score": combined_score,
    }


def _stage_try_early_stop(
    *,
    step: int,
    combined_score: float,
    evaluation: dict[str, Any],
    counters: CounterState,
    actions: list[dict[str, Any]],
    history: list[dict[str, Any]],
    step_started_at: float,
    step_min_ms: int,
    domain_events: list[dict[str, Any]],
) -> str | None:
    # 阶段 2：Policy Gate（早停闸门）
    early_stop = _early_stop_decision(
        evaluation=evaluation,
        good_small_fluct_count=counters.good_small_fluct_count,
        no_improve_count=counters.no_improve_count,
    )
    if early_stop is None:
        return None

    action_name, reason, step_thought = early_stop
    thought = _ensure_thought(step_thought, llm_used=False, llm_tool_name="numeric")

    return _stop_iteration(
        actions=actions,
        history=history,
        step=step,
        action_name=action_name,
        reason=reason,
        combined_score=combined_score,
        thought=thought,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        event_sink=domain_events,
        evaluation=evaluation,
    )


def _select_next_profile(
    *,
    llm_enabled: bool,
    llm_cooldown_left: int,
    profile: dict[str, float],
    features: dict[str, Any],
    target_center: float,
    style_id: str,
    history: list[dict[str, Any]],
    request_api_key: str,
    evaluation: dict[str, Any],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    # 阶段 3A：Plan（候选动作生成：LLM 优先，numeric 兜底）
    if llm_enabled and llm_cooldown_left <= 0:
        try:
            llm_result = llm_step_fn(
                profile=profile,
                features=features,
                target_center_db=target_center,
                style_id=style_id,
                history=history,
                api_key_override=request_api_key,
            )
            return {
                "next_profile": llm_result["next_profile"],
                "step_thought": llm_result.get("thought", ""),
                "step_llm_used": bool(llm_result.get("llm_used", False)),
                "llm_tool_name": llm_result.get("tool_name", "adjust_all"),
                "llm_tool_args": llm_result.get("tool_args", {}),
                "llm_error_code": llm_result.get("error_code"),
                "used_exception_fallback": False,
                "cooldown_consumed": False,
            }
        except Exception:
            return {
                "next_profile": _call_numeric_step_compat(
                    numeric_step_fn, profile, features, target_center, history
                ),
                "step_thought": f"LLM 调用异常，已回退数值公式调参：error_db={evaluation.get('error_db')}",
                "step_llm_used": False,
                "llm_tool_name": "numeric_fallback_on_exception",
                "llm_tool_args": {},
                "llm_error_code": "llm_step_exception",
                "used_exception_fallback": True,
                "cooldown_consumed": False,
            }

    next_profile = _call_numeric_step_compat(
        numeric_step_fn, profile, features, target_center, history
    )
    if llm_enabled and llm_cooldown_left > 0:
        step_thought = f"LLM 冷却中，数值公式调参：error_db={evaluation.get('error_db')}"
        cooldown_consumed = True
    else:
        step_thought = f"数值公式调参：error_db={evaluation.get('error_db')}"
        cooldown_consumed = False

    return {
        "next_profile": next_profile,
        "step_thought": step_thought,
        "step_llm_used": False,
        "llm_tool_name": "numeric",
        "llm_tool_args": {},
        "llm_error_code": None,
        "used_exception_fallback": False,
        "cooldown_consumed": cooldown_consumed,
    }


def _stage_decide_next_profile(
    *,
    style_id: str,
    target_center: float,
    request_api_key: str,
    llm_enabled: bool,
    llm_invalid_error_codes: set[str],
    counters: CounterState,
    profile: dict[str, float],
    features: dict[str, Any],
    evaluation: dict[str, Any],
    history: list[dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
) -> dict[str, Any]:
    # 阶段 3B：Decide（策略闸门 + 安全护栏）
    selection = _select_next_profile(
        llm_enabled=llm_enabled,
        llm_cooldown_left=counters.llm_cooldown_left,
        profile=profile,
        features=features,
        target_center=target_center,
        style_id=style_id,
        history=history,
        request_api_key=request_api_key,
        evaluation=evaluation,
        numeric_step_fn=numeric_step_fn,
        llm_step_fn=llm_step_fn,
    )

    if selection["used_exception_fallback"]:
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2

    if selection["cooldown_consumed"]:
        counters.llm_cooldown_left -= 1

    step_thought = _ensure_thought(
        selection["step_thought"],
        llm_used=selection["step_llm_used"],
        llm_tool_name=selection["llm_tool_name"],
    )
    history[-1]["thought"] = step_thought
    history[-1]["llm_used"] = selection["step_llm_used"]
    selection["step_thought"] = step_thought

    llm_error_code = selection["llm_error_code"]
    if llm_error_code in llm_invalid_error_codes:
        counters.llm_invalid_count += 1
        if counters.llm_invalid_count >= 2:
            counters.llm_cooldown_left = 2
    elif selection["step_llm_used"]:
        counters.llm_invalid_count = 0

    return selection


def _stage_apply_decision(
    *,
    step: int,
    llm_enabled: bool,
    target_center: float,
    profile: dict[str, float],
    features: dict[str, Any],
    evaluation: dict[str, Any],
    combined_score: float,
    step_started_at: float,
    step_min_ms: int,
    history: list[dict[str, Any]],
    actions: list[dict[str, Any]],
    domain_events: list[dict[str, Any]],
    counters: CounterState,
    numeric_step_fn: Callable[..., dict[str, float]],
    selection: dict[str, Any],
) -> dict[str, Any]:
    # 阶段 4：Act（执行动作，更新世界状态）
    step_thought = selection["step_thought"]
    step_llm_used = selection["step_llm_used"]
    llm_tool_name = selection["llm_tool_name"]
    llm_tool_args = selection["llm_tool_args"]
    llm_error_code = selection["llm_error_code"]
    next_profile = selection["next_profile"]

    if llm_enabled and llm_tool_name == "finish":
        stop_reason = _stop_iteration(
            actions=actions,
            history=history,
            step=step,
            action_name="stop_llm_finish",
            reason="llm_finish",
            combined_score=combined_score,
            thought=step_thought,
            step_started_at=step_started_at,
            step_min_ms=step_min_ms,
            event_sink=domain_events,
            evaluation=evaluation,
            llm_used=step_llm_used,
            error_code=llm_error_code,
            include_error_code=True,
            extra_action_fields={
                "tool": llm_tool_name,
                "reason": str(llm_tool_args.get("reason", "LLM 主动判断达标")),
                "thought": step_thought,
                "llm_used": step_llm_used,
                "error_code": llm_error_code,
            },
        )
        return {"profile": profile, "stop_reason": stop_reason, "stopped": True}

    changed = _profile_changed_significantly(profile, next_profile)
    if not changed:
        if step == 1:
            forced_numeric = _call_numeric_step_compat(
                numeric_step_fn, profile, features, target_center, history
            )
            if _profile_changed_significantly(profile, forced_numeric):
                counters.forced_numeric_count += 1
                actions.append(
                    {
                        "step": step,
                        "action": "fallback_numeric_update",
                        "reason": "llm_no_change_at_first_step",
                        "from": dict(profile),
                        "to": dict(forced_numeric),
                        "error_db": evaluation.get("error_db"),
                        "thought": "首步LLM未产生有效改动，回退数值策略继续迭代。",
                        "llm_used": False,
                        "error_code": llm_error_code,
                        "combined_score": round(float(combined_score), 4),
                    }
                )
                _finalize_step_and_collect_event(
                    history=history,
                    step_started_at=step_started_at,
                    step_min_ms=step_min_ms,
                    thought="首步LLM无变化，已切换数值步进。",
                    event_sink=domain_events,
                    step=step,
                    action="fallback_numeric_update",
                    evaluation=evaluation,
                    combined_score=combined_score,
                    llm_used=False,
                    error_code=llm_error_code,
                    include_error_code=True,
                )
                return {"profile": forced_numeric, "stop_reason": None, "stopped": False}

        action_name = "stop_no_profile_change"
        stop_reason = "profile_converged"
        error_db = evaluation.get("error_db")
        if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
            action_name = "stop_profile_limit_reached"
            stop_reason = "profile_limit_reached"

        stop_reason = _stop_iteration(
            actions=actions,
            history=history,
            step=step,
            action_name=action_name,
            reason=stop_reason,
            combined_score=combined_score,
            thought=step_thought,
            step_started_at=step_started_at,
            step_min_ms=step_min_ms,
            event_sink=domain_events,
            evaluation=evaluation,
            llm_used=step_llm_used,
            error_code=llm_error_code,
            include_error_code=True,
            extra_action_fields={
                "thought": step_thought,
                "llm_used": step_llm_used,
                "error_code": llm_error_code,
            },
        )
        return {"profile": profile, "stop_reason": stop_reason, "stopped": True}

    action_name = llm_tool_name if llm_enabled and step_llm_used else "numeric_update"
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
            "combined_score": round(float(combined_score), 4),
        }
    )

    _finalize_step_and_collect_event(
        history=history,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        thought=step_thought,
        event_sink=domain_events,
        step=step,
        action=action_name,
        evaluation=evaluation,
        combined_score=combined_score,
        llm_used=step_llm_used,
        error_code=llm_error_code,
        include_llm_used=True,
        include_error_code=True,
    )

    return {"profile": next_profile, "stop_reason": None, "stopped": False}


def _finalize_run(runtime: RuntimeState) -> dict[str, Any]:
    # Finalize：若最后一步不是最佳步，则回滚到最佳快照，保证输出最优可用
    if runtime.best.step > 0 and runtime.best.step != len(runtime.history):
        runtime.actions.append(
            {
                "step": len(runtime.history),
                "action": "rollback_to_best",
                "reason": "best_checkpoint_selected",
                "best_step": int(runtime.best.step),
                "best_score": (
                    round(float(runtime.best.score), 4)
                    if np.isfinite(runtime.best.score)
                    else None
                ),
            }
        )
        runtime.profile = dict(runtime.best.profile)
        if runtime.best.applied is not None:
            runtime.applied = runtime.best.applied
        if runtime.best.features is not None:
            runtime.final_features = runtime.best.features
        if runtime.best.evaluation is not None:
            runtime.final_evaluation = runtime.best.evaluation

    total_elapsed_ms = (time.perf_counter() - runtime.started_at) * 1000.0
    runtime.domain_events.append(
        {
            "event_type": "upload_tune_completed",
            "payload": {
                "steps": len(runtime.history),
                "fit": runtime.final_evaluation.get("fit")
                if runtime.final_evaluation
                else None,
                "best_score": (
                    round(float(runtime.best.score), 4)
                    if np.isfinite(runtime.best.score)
                    else None
                ),
                "best_step": int(runtime.best.step),
                "stop_reason": runtime.stop_reason,
                "total_elapsed_ms": round(total_elapsed_ms, 2),
                "llm_invalid_count": int(runtime.counters.llm_invalid_count),
                "forced_numeric_count": int(runtime.counters.forced_numeric_count),
            },
        }
    )

    return {
        "applied_audio": runtime.applied,
        "profile": runtime.profile,
        "history": runtime.history,
        "actions": runtime.actions,
        "final_features": runtime.final_features,
        "final_evaluation": runtime.final_evaluation,
        "best_score": float(runtime.best.score)
        if np.isfinite(runtime.best.score)
        else None,
        "best_step": int(runtime.best.step),
        "steps": runtime.steps,
        "step_min_ms": runtime.step_min_ms,
        "stop_reason": runtime.stop_reason,
        "total_elapsed_ms": total_elapsed_ms,
        "agent_debug": {
            "llm_invalid_count": int(runtime.counters.llm_invalid_count),
            "forced_numeric_count": int(runtime.counters.forced_numeric_count),
            "llm_cooldown_left": int(max(0, runtime.counters.llm_cooldown_left)),
        },
        "domain_events": runtime.domain_events,
    }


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
    apply_profile_fn: Callable[[np.ndarray, dict[str, float]], np.ndarray],
    extract_features_fn: Callable[[np.ndarray, int], dict[str, Any]],
    evaluate_step_fn: Callable[[dict[str, Any], float], dict[str, Any]],
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
) -> dict[str, Any]:
    # 编排入口（Orchestrator）：
    # Init -> Observe/Evaluate -> PolicyGate -> Plan/Decide -> Act -> Finalize
    runtime = _init_runtime(
        audio_data=audio_data,
        samplerate=samplerate,
        target_center=target_center,
        max_steps=max_steps,
        min_step_ms=min_step_ms,
        use_llm=use_llm,
        request_api_key=request_api_key,
        default_profile_fn=default_profile_fn,
        extract_features_fn=extract_features_fn,
        evaluate_step_fn=evaluate_step_fn,
    )

    for step in range(1, runtime.steps + 1):
        step_started_at = time.perf_counter()

        step_state = _stage_evaluate_and_track(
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
        )
        runtime.applied = step_state["applied"]
        features = step_state["features"]
        evaluation = step_state["evaluation"]
        combined_score = step_state["combined_score"]
        runtime.final_features = features
        runtime.final_evaluation = evaluation

        maybe_stop = _stage_try_early_stop(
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

        selection = _stage_decide_next_profile(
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
        )

        applied_decision = _stage_apply_decision(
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
            selection=selection,
        )
        runtime.profile = applied_decision["profile"]
        if applied_decision["stopped"]:
            runtime.stop_reason = applied_decision["stop_reason"]
            break

    return _finalize_run(runtime)
