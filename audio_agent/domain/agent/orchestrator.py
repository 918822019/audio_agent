from __future__ import annotations

# typing: 用于类型标注，便于静态检查与阅读理解
from typing import Any, Callable
import logging
import numpy as np
import time


# 模块级日志器，供调试或上层接入日志系统时使用
logger = logging.getLogger(__name__)


def _to_float(value: Any) -> float | None:
    """
    尝试将任意值安全转换为 float。
    - 转换失败返回 None
    - 非有限值（NaN/Inf）返回 None
    """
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
    """
    计算综合评分（越小越好）。
    评分由三部分加权组成：
    1) loudness_term：与目标响度中心的偏差（绝对值）
    2) dynamic_term：动态范围超过阈值时的惩罚
    3) peak_term：峰值过高（接近/超过 -1dB）时的惩罚

    该分数用于“最佳步”比较、早停辅助判断与回滚决策。
    """
    # 各项权重：可通过实验调节
    w_loudness = 1.0
    w_dynamic = 0.4
    w_peak = 8.0

    # 从特征中读取核心指标
    rms_db = _to_float(features.get("avg_rms_db"))
    peak_db = _to_float(features.get("peak_db"))
    dynamic_span_db = _to_float(features.get("dynamic_span_db"))

    # 优先使用 evaluate_step_fn 输出的 error_db
    error_db = _to_float(evaluation.get("error_db"))
    if error_db is None:
        # 若缺失，尝试由 target_center - rms_db 推导
        if rms_db is not None:
            error_db = float(target_center) - rms_db
        else:
            # 连 rms 也不可用时给一个较大默认误差，避免误判为好结果
            error_db = 60.0

    # 响度项：误差绝对值
    loudness_term = abs(float(error_db))

    # 动态项：仅在动态范围超过 18dB 时惩罚
    dynamic_term = 0.0
    if dynamic_span_db is not None and dynamic_span_db > 18.0:
        dynamic_term = dynamic_span_db - 18.0

    # 峰值项：仅在峰值高于 -1dB 时惩罚（越高惩罚越大）
    peak_term = 0.0
    if peak_db is not None and peak_db > -1.0:
        peak_term = peak_db + 1.0

    # 加权求和，得到最终综合分
    score = w_loudness * loudness_term + w_dynamic * dynamic_term + w_peak * peak_term
    return float(score)


def _relative_improve(prev_best: float, current: float) -> float:
    """
    计算相对改进率：
      (prev_best - current) / max(abs(prev_best), 1e-9)
    - 结果 > 0：有改进
    - 结果 ≈ 0：变化很小
    - 结果 < 0：退化
    """
    if not np.isfinite(prev_best):
        # 若历史 best 无效，视作首次改进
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
    """
    判断 profile 是否“有显著变化”。
    通过多个关键参数的绝对差值与阈值比较，任一超阈值即认为变化显著。
    用于避免无意义小抖动导致的无穷迭代。
    """

    # 安全取浮点：字段缺失或异常时回退默认值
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
    """
    兼容调用 numeric_step_fn：
    - 优先尝试带 history 的新签名
    - 若函数不支持 history 参数，则回退旧签名
    """
    try:
        return numeric_step_fn(profile, features, target_center, history=history)
    except TypeError as e:
        msg = str(e)
        if "unexpected keyword argument 'history'" in msg:
            return numeric_step_fn(profile, features, target_center)
        raise


def _ensure_thought(thought: Any, *, llm_used: bool, llm_tool_name: str) -> str:
    """
    规范化 thought（步骤说明/推理文案）：
    - 有内容则直接使用
    - 为空时根据是否使用 LLM 生成兜底文本
    """
    t = ""
    if thought is not None:
        t = str(thought).strip()
    if t:
        return t
    if llm_used:
        return f"LLM 未返回推理过程，已按工具 {llm_tool_name} 执行。"
    return "数值公式调参。"


def _compute_step_elapsed_ms(step_started_at: float, step_min_ms: int) -> float:
    """
    计算单步耗时（毫秒）并强制满足最小时长：
    - 若执行过快且配置了 step_min_ms，则 sleep 补足
    - 返回值四舍五入到 2 位小数
    """
    # 先计算当前已消耗时长
    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    # 若未达到最小时长，则主动 sleep 补足到阈值，保证“每步最短可观察耗时”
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
    """
    组装并写入单步事件（upload_tune_step）到事件列表。
    通过 include_* 控制是否输出可选字段，避免事件 schema 过度膨胀。
    """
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
    """
    完成单步收尾：
    1) 计算并记录耗时
    2) 回填 history 的 thought/llm_used/step_elapsed_ms
    3) 发送 upload_tune_step 事件
    返回本步耗时（毫秒）
    """
    # 统一计算该步耗时（含最小步时长补齐逻辑）
    step_elapsed_ms = _compute_step_elapsed_ms(step_started_at, step_min_ms)

    # 回填本步 history（注意 history[-1] 在主流程中已提前 append 占位）
    history[-1]["step_elapsed_ms"] = step_elapsed_ms
    history[-1]["thought"] = thought
    if llm_used is not None:
        history[-1]["llm_used"] = bool(llm_used)

    # 同步输出领域事件，供上层 API 或埋点系统消费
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
    """
    统一停止流程：
    - 追加停止 action
    - 完成当前 step 收尾与事件发送
    - 返回 stop reason（供外层赋值）
    """
    # 先记录动作轨迹：用于最终 actions 输出与调试还原
    action_item: dict[str, Any] = {
        "step": step,
        "action": action_name,
        "reason": reason,
        "combined_score": round(float(combined_score), 4),
    }
    if extra_action_fields:
        action_item.update(extra_action_fields)
    actions.append(action_item)

    # 统一做本步收口（填 history + 记事件）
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
    """
    早停策略决策：
    返回 (action_name, stop_reason, thought) 或 None
    规则：
    1) fit=good 且稳定小波动 -> 提前停止（稳定达标）
    2) fit=good -> 直接停止（已达标）
    3) 连续多轮无改进 -> 提前停止并后续回滚最佳
    """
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
) -> dict[str, Any]:
    """
    初始化运行时上下文（runtime dict）：
    - 参数归一化（steps / step_min_ms）
    - 初始 profile、初始特征评估快照
    - 各类状态容器（history/actions/domain_events）
    - 最优快照 best 与计数器 counters
    """
    # 限制步数与步耗时边界，避免外部传参导致过大开销
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    # 初始化配置与轨迹容器
    profile = default_profile_fn()
    history: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []
    domain_events: list[dict[str, Any]] = []

    # 初始化“当前应用音频”与初始评估（用于最终兜底返回）
    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    # LLM 仅在显式开启且 key 非空时可用
    llm_enabled = bool(use_llm and str(request_api_key or "").strip())

    # best: 记录历史最优步对应的 profile/特征/评估/音频快照
    best = {
        "score": float("inf"),
        "step": 0,
        "profile": dict(profile),
        "features": None,
        "evaluation": None,
        "applied": applied.copy(),
    }

    # 过程计数器：用于早停、降级与调试
    counters = {
        "no_improve_count": 0,        # 连续无改进次数
        "good_small_fluct_count": 0,  # 达标后小波动次数
        "llm_invalid_count": 0,       # LLM 无效/异常累计次数
        "forced_numeric_count": 0,    # 首步强制回退 numeric 次数
        "llm_cooldown_left": 0,       # LLM 冷却剩余步数
    }

    # 这些 error_code 认为是“LLM 无效响应”类型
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

    return {
        "steps": steps,
        "step_min_ms": step_min_ms,
        "profile": profile,
        "history": history,
        "actions": actions,
        "domain_events": domain_events,
        "applied": applied,
        "final_features": final_features,
        "final_evaluation": final_evaluation,
        "started_at": started_at,
        "llm_enabled": llm_enabled,
        "best": best,
        "counters": counters,
        "llm_invalid_error_codes": llm_invalid_error_codes,
        "stop_reason": "max_steps_reached",
    }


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
    """
    执行“单步评估”的纯流程：
    1) 应用 profile 到原始音频
    2) 抽取声学特征
    3) 评估与目标中心偏差
    4) 计算综合分
    """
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
    best: dict[str, Any],
    counters: dict[str, int],
) -> float:
    """
    更新历史最佳与统计计数器：
    - 若本步更优，则刷新 best 快照并重置 no_improve_count
    - 若未改进，则 no_improve_count +1
    - 根据 fit + 改进幅度更新 good_small_fluct_count
    """
    prev_best = best["score"]
    improved = combined_score < best["score"]
    improve_ratio = _relative_improve(prev_best, combined_score)

    if improved:
        best["score"] = combined_score
        best["step"] = step
        best["profile"] = dict(profile)
        best["features"] = features
        best["evaluation"] = evaluation
        best["applied"] = applied.copy()
        counters["no_improve_count"] = 0
    else:
        counters["no_improve_count"] += 1

    if evaluation.get("fit") == "good":
        if abs(improve_ratio) < 0.01:
            counters["good_small_fluct_count"] += 1
        else:
            counters["good_small_fluct_count"] = 0
    else:
        counters["good_small_fluct_count"] = 0

    return improve_ratio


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
    """
    追加本步 history 占位记录：
    - thought/step_elapsed_ms 先置默认值
    - 本步尾部由 _finalize_step_and_collect_event 回填
    """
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
    """
    选择下一步 profile（策略路由器）：
    - LLM 可用且非冷却：优先走 LLM
    - LLM 异常：自动回退 numeric
    - LLM 不可用或冷却中：直接 numeric
    返回统一结构，供主循环后续处理。
    """
    step_llm_used = False
    llm_tool_name = "numeric"
    llm_tool_args: dict[str, Any] = {}
    llm_error_code = None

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
            next_profile = llm_result["next_profile"]
            step_thought = llm_result.get("thought", "")
            step_llm_used = bool(llm_result.get("llm_used", False))
            llm_tool_name = llm_result.get("tool_name", "adjust_all")
            llm_tool_args = llm_result.get("tool_args", {})
            llm_error_code = llm_result.get("error_code")
            used_exception_fallback = False
        except Exception:
            next_profile = _call_numeric_step_compat(
                numeric_step_fn, profile, features, target_center, history
            )
            step_thought = (
                f"LLM 调用异常，已回退数值公式调参：error_db={evaluation.get('error_db')}"
            )
            step_llm_used = False
            llm_tool_name = "numeric_fallback_on_exception"
            llm_tool_args = {}
            llm_error_code = "llm_step_exception"
            used_exception_fallback = True
    else:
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

    return {
        "next_profile": next_profile,
        "step_thought": step_thought,
        "step_llm_used": step_llm_used,
        "llm_tool_name": llm_tool_name,
        "llm_tool_args": llm_tool_args,
        "llm_error_code": llm_error_code,
        "used_exception_fallback": used_exception_fallback,
        "cooldown_consumed": False,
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
    """
    Agent 调参主流程（领域核心编排）：
    - 每步：应用 profile -> 提取特征 -> 评估 -> 计算综合分
    - 根据策略：早停 / LLM 调参 / 数值调参 / 回退
    - 记录 history、actions、domain_events
    - 结束时可回滚到历史最佳步，输出完整结果
    """
    # -----------------------------
    # A. 初始化阶段
    # -----------------------------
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

    # 从 runtime 中解包可变状态对象（引用语义）
    steps = runtime["steps"]
    step_min_ms = runtime["step_min_ms"]
    profile = runtime["profile"]
    history = runtime["history"]
    actions = runtime["actions"]
    domain_events = runtime["domain_events"]
    applied = runtime["applied"]
    final_features = runtime["final_features"]
    final_evaluation = runtime["final_evaluation"]
    started_at = runtime["started_at"]
    llm_enabled = runtime["llm_enabled"]
    best = runtime["best"]
    counters = runtime["counters"]
    llm_invalid_error_codes = runtime["llm_invalid_error_codes"]
    stop_reason = runtime["stop_reason"]

    # -----------------------------
    # B. 主迭代阶段
    # -----------------------------
    for step in range(1, steps + 1):
        step_started_at = time.perf_counter()

        # B1) 评估当前 profile 在本步的表现
        applied, features, evaluation, combined_score = _evaluate_current_step(
            audio_data=audio_data,
            profile=profile,
            samplerate=samplerate,
            target_center=target_center,
            apply_profile_fn=apply_profile_fn,
            extract_features_fn=extract_features_fn,
            evaluate_step_fn=evaluate_step_fn,
        )

        # B2) 更新最优快照与计数器（无改进次数/小波动次数）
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

        # B3) 写入本步历史（先占位，后回填 thought/elapsed）
        _append_history(
            history=history,
            step=step,
            profile=profile,
            features=features,
            evaluation=evaluation,
            combined_score=combined_score,
            best_score=best["score"],
            best_step=best["step"],
        )

        # 同步更新最终快照（若后续发生回滚会覆盖）
        final_features = features
        final_evaluation = evaluation

        # B4) 早停判断（达标停止 / 无改进停止）
        early_stop = _early_stop_decision(
            evaluation=evaluation,
            good_small_fluct_count=counters["good_small_fluct_count"],
            no_improve_count=counters["no_improve_count"],
        )
        if early_stop is not None:
            action_name, stop_reason, step_thought = early_stop
            thought = _ensure_thought(
                step_thought,
                llm_used=False,
                llm_tool_name="numeric",
            )
            stop_reason = _stop_iteration(
                actions=actions,
                history=history,
                step=step,
                action_name=action_name,
                reason=stop_reason,
                combined_score=combined_score,
                thought=thought,
                step_started_at=step_started_at,
                step_min_ms=step_min_ms,
                event_sink=domain_events,
                evaluation=evaluation,
            )
            break

        # B5) 选择“下一步 profile”（LLM / numeric / fallback）
        selection = _select_next_profile(
            llm_enabled=llm_enabled,
            llm_cooldown_left=counters["llm_cooldown_left"],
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

        next_profile = selection["next_profile"]
        step_thought = selection["step_thought"]
        step_llm_used = selection["step_llm_used"]
        llm_tool_name = selection["llm_tool_name"]
        llm_tool_args = selection["llm_tool_args"]
        llm_error_code = selection["llm_error_code"]

        # 若这一步触发了 LLM 异常回退，累积 invalid 计数并可能开启冷却
        if selection["used_exception_fallback"]:
            counters["llm_invalid_count"] += 1
            if counters["llm_invalid_count"] >= 2:
                counters["llm_cooldown_left"] = 2

        # 若消耗了冷却步数，递减剩余冷却
        if selection["cooldown_consumed"]:
            counters["llm_cooldown_left"] -= 1

        # B6) 兜底 thought + 回填 history 当前步
        step_thought = _ensure_thought(
            step_thought, llm_used=step_llm_used, llm_tool_name=llm_tool_name
        )
        history[-1]["thought"] = step_thought
        history[-1]["llm_used"] = step_llm_used

        # B7) 按 error_code 更新 invalid 计数；若本步成功使用 LLM 则清零
        if llm_error_code in llm_invalid_error_codes:
            counters["llm_invalid_count"] += 1
            if counters["llm_invalid_count"] >= 2:
                counters["llm_cooldown_left"] = 2
        elif step_llm_used:
            counters["llm_invalid_count"] = 0

        # B8) LLM 明确 finish：立即停止
        if llm_enabled and llm_tool_name == "finish":
            action_name = "stop_llm_finish"
            stop_reason = "llm_finish"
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
                    "tool": llm_tool_name,
                    "reason": str(llm_tool_args.get("reason", "LLM 主动判断达标")),
                    "thought": step_thought,
                    "llm_used": step_llm_used,
                    "error_code": llm_error_code,
                },
            )
            break

        # B9) 判断 next_profile 是否有实质变化
        changed = _profile_changed_significantly(profile, next_profile)

        if not changed:
            # 特殊处理：首步无变化时，强制尝试 numeric 一次，避免起步卡死
            if step == 1:
                forced_numeric = _call_numeric_step_compat(
                    numeric_step_fn, profile, features, target_center, history
                )
                forced_changed = _profile_changed_significantly(profile, forced_numeric)
                if forced_changed:
                    counters["forced_numeric_count"] += 1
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
                    profile = forced_numeric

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
                    continue

            # 非首步或首步强制后仍无变化：判断是收敛还是触达边界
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
            break

        # B10) 正常推进：记录动作、更新 profile、收口本步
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
        profile = next_profile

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

    # -----------------------------
    # C. 结束收尾阶段
    # -----------------------------
    # 若最终停在“非最佳步”，执行回滚到历史最佳快照
    if best["step"] > 0 and best["step"] != len(history):
        actions.append(
            {
                "step": len(history),
                "action": "rollback_to_best",
                "reason": "best_checkpoint_selected",
                "best_step": int(best["step"]),
                "best_score": (
                    round(float(best["score"]), 4) if np.isfinite(best["score"]) else None
                ),
            }
        )
        profile = dict(best["profile"])
        applied = best["applied"]
        if best["features"] is not None:
            final_features = best["features"]
        if best["evaluation"] is not None:
            final_evaluation = best["evaluation"]

    total_elapsed_ms = (time.perf_counter() - started_at) * 1000.0

    # 发送结束事件（包括 stop_reason / best 信息 / 统计计数器）
    domain_events.append(
        {
            "event_type": "upload_tune_completed",
            "payload": {
                "steps": len(history),
                "fit": final_evaluation.get("fit") if final_evaluation else None,
                "best_score": (
                    round(float(best["score"]), 4) if np.isfinite(best["score"]) else None
                ),
                "best_step": int(best["step"]),
                "stop_reason": stop_reason,
                "total_elapsed_ms": round(total_elapsed_ms, 2),
                "llm_invalid_count": int(counters["llm_invalid_count"]),
                "forced_numeric_count": int(counters["forced_numeric_count"]),
            },
        }
    )

    # 统一返回领域结果对象（供 API 层封装返回）
    return {
        "applied_audio": applied,
        "profile": profile,
        "history": history,
        "actions": actions,
        "final_features": final_features,
        "final_evaluation": final_evaluation,
        "best_score": float(best["score"]) if np.isfinite(best["score"]) else None,
        "best_step": int(best["step"]),
        "steps": steps,
        "step_min_ms": step_min_ms,
        "stop_reason": stop_reason,
        "total_elapsed_ms": total_elapsed_ms,
        "agent_debug": {
            "llm_invalid_count": int(counters["llm_invalid_count"]),
            "forced_numeric_count": int(counters["forced_numeric_count"]),
            "llm_cooldown_left": int(max(0, counters["llm_cooldown_left"])),
        },
        "domain_events": domain_events,
    }
