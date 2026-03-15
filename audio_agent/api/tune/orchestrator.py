from __future__ import annotations

from typing import Any, Callable
import numpy as np
import time


def _to_float(value: Any) -> float | None:
    """
    尝试将任意值转换为有限浮点数（finite float）。

    返回规则：
      - 可转换且为有限值（非 NaN / 非 Inf） -> float
      - 否则 -> None

    作用：
      避免评分/日志中出现 NaN、Inf 导致排序和 JSON 序列化异常。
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
    计算多目标综合评分（越低越好）。

    当前版本由三项组成：
      1) 响度误差项（主项）: |error_db|
      2) 动态惩罚项       : max(dynamic_span_db - 18, 0)
      3) 峰值惩罚项       : peak_db > -1 dBFS 时惩罚（削波风险）

    评分公式：
      score = w_loudness * loudness_term
            + w_dynamic  * dynamic_term
            + w_peak     * peak_term

    权重说明：
      - w_loudness = 1.0  ：响度是主目标
      - w_dynamic  = 0.4  ：动态次目标
      - w_peak     = 8.0  ：峰值风险权重大（防爆音）

    参数:
      features: 当前特征（avg_rms_db/peak_db/dynamic_span_db）
      evaluation: 当前评估（可能含 error_db）
      target_center: 目标响度中心（dBFS）

    返回:
      综合评分（float，越低越优）。
    """
    w_loudness = 1.0
    w_dynamic = 0.4
    w_peak = 8.0

    rms_db = _to_float(features.get("avg_rms_db"))
    peak_db = _to_float(features.get("peak_db"))
    dynamic_span_db = _to_float(features.get("dynamic_span_db"))

    # 优先使用 evaluation 提供的 error_db；没有则用 target-rms 自算
    error_db = _to_float(evaluation.get("error_db"))
    if error_db is None:
        if rms_db is not None:
            error_db = float(target_center) - rms_db
        else:
            # 连 rms 都没有时给一个大惩罚，推动系统尽快修复输入链路
            error_db = 60.0

    loudness_term = abs(float(error_db))

    dynamic_term = 0.0
    if dynamic_span_db is not None and dynamic_span_db > 18.0:
        dynamic_term = dynamic_span_db - 18.0

    peak_term = 0.0
    if peak_db is not None and peak_db > -1.0:
        # 例如 peak=-0.5 => 0.5 惩罚
        peak_term = peak_db + 1.0

    score = (
        w_loudness * loudness_term
        + w_dynamic * dynamic_term
        + w_peak * peak_term
    )
    return float(score)


def _relative_improve(prev_best: float, current: float) -> float:
    """
    计算相对改善率：(prev_best - current) / |prev_best|。

    语义：
      - >0 表示变好（分数下降）
      - <0 表示变差（分数上升）

    保护：
      prev_best 过小/无穷时做防护，避免除零或异常放大。
    """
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
    """
    判断 profile 是否发生“显著变化”。

    目的：
      - 避免因浮点抖动触发无意义迭代；
      - 当参数变化低于阈值时，可认为已收敛/到达边界。

    参数:
      old_profile/new_profile: 前后 profile
      eps_*: 各字段变化阈值

    返回:
      True: 有显著变化
      False: 变化过小，可视为不变
    """

    def _f(d: dict[str, Any], k: str, default: float) -> float:
        try:
            return float(d.get(k, default))
        except Exception:
            return float(default)

    if abs(_f(new_profile, "gain_db", 0.0) - _f(old_profile, "gain_db", 0.0)) > eps_gain_db:
        return True
    if abs(_f(new_profile, "compressor_ratio", 2.0) - _f(old_profile, "compressor_ratio", 2.0)) > eps_ratio:
        return True
    if abs(_f(new_profile, "compressor_threshold_db", -18.0) - _f(old_profile, "compressor_threshold_db", -18.0)) > eps_threshold_db:
        return True
    if abs(_f(new_profile, "eq_low_db", 0.0) - _f(old_profile, "eq_low_db", 0.0)) > eps_eq_db:
        return True
    if abs(_f(new_profile, "eq_presence_db", 0.0) - _f(old_profile, "eq_presence_db", 0.0)) > eps_eq_db:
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
    兼容 numeric_step_fn 新旧签名：

    支持两种函数签名：
      - 新版：fn(profile, features, target_center, history=history)
      - 旧版：fn(profile, features, target_center)

    做法：
      - 先按新版调用；
      - 若抛出 “unexpected keyword argument 'history'” 则降级旧版调用。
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
    保证每一步都有可展示的 thought 文本（避免空字符串）。

    规则：
      - 若 thought 非空，直接返回；
      - 若 LLM 路径，返回“LLM 未返回推理过程...”兜底文案；
      - 若数值路径，返回“数值公式调参”。

    作用：
      前端/日志可直接展示，不需要再处理空值。
    """
    t = ""
    if thought is not None:
        t = str(thought).strip()
    if t:
        return t
    if llm_used:
        return f"LLM 未返回推理过程，已按工具 {llm_tool_name} 执行。"
    return "数值公式调参。"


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
    numeric_step_fn: Callable[..., dict[str, float]],
    llm_step_fn: Callable[..., dict[str, Any]],
    default_profile_fn: Callable[[], dict[str, float]],
    emit_event_fn: Callable[..., None],
) -> dict[str, Any]:
    """
    Agent 调音主编排函数（核心迭代闭环）。

    整体流程（每步）：
      1) 按当前 profile 应用音频
      2) 提取特征
      3) 评估 fit/error_db
      4) 计算 combined_score，维护 best checkpoint
      5) 触发停止条件（fit达标/无改进早停/无变化停止等）
      6) 否则生成下一步 profile（LLM 或 数值）
      7) 发出 step 事件并进入下一轮

    停止策略：
      - fit_reached
      - early_stop_good_stable
      - early_stop_no_improve
      - profile_converged / profile_limit_reached
      - llm_finish
      - max_steps_reached（默认）

    结束策略：
      - 若 best_step != 最后一步，执行 rollback_to_best（回滚最佳步结果）

    返回:
      包含 applied_audio/profile/history/actions/final_features/final_evaluation
      以及 best_score/best_step/stop_reason/agent_debug 等调试字段。
    """
    # 统一参数钳制，避免外部传入异常值
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    # 初始 profile
    profile = default_profile_fn()

    # 过程记录
    history = []
    actions = []

    # 初始化最终结果占位
    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    # 最优 checkpoint
    best_score = float("inf")
    best_step = 0
    best_profile = dict(profile)
    best_features: dict[str, Any] | None = None
    best_evaluation: dict[str, Any] | None = None
    best_applied = applied.copy()

    # 早停状态计数器
    no_improve_count = 0
    good_small_fluct_count = 0
    stop_reason = "max_steps_reached"

    # LLM 稳定性治理计数器
    llm_invalid_count = 0
    forced_numeric_count = 0
    llm_cooldown_left = 0
    llm_invalid_error_codes = {
        "llm_invalid_tool_name",
        "llm_invalid_tool_args",
        "llm_parse_failed",
    }

    # 广播开始事件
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

    # =========================
    # 主迭代循环
    # =========================
    for step in range(1, steps + 1):
        step_started_at = time.perf_counter()

        # 1) 应用 profile
        applied = apply_profile_fn(audio_data, profile)

        # 2) 提取特征
        features = extract_features_fn(applied, samplerate)

        # 3) 评估当前步
        evaluation = evaluate_step_fn(features, target_center)

        # 4) 综合评分（越低越好）
        combined_score = _compute_combined_score(
            features=features,
            evaluation=evaluation,
            target_center=target_center,
        )

        action_name = "evaluate"
        step_thought = ""
        step_llm_used = False

        # 5) 最优点维护
        prev_best = best_score
        improved = combined_score < best_score
        improve_ratio = _relative_improve(prev_best, combined_score)

        if improved:
            best_score = combined_score
            best_step = step
            best_profile = dict(profile)
            best_features = features
            best_evaluation = evaluation
            best_applied = applied.copy()
            no_improve_count = 0
        else:
            no_improve_count += 1

        # good 且提升极小 -> 统计稳定波动
        if evaluation.get("fit") == "good":
            if abs(improve_ratio) < 0.01:
                good_small_fluct_count += 1
            else:
                good_small_fluct_count = 0
        else:
            good_small_fluct_count = 0

        # 记录 history（先写基础信息，后续再填 thought/elapsed）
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

        final_features = features
        final_evaluation = evaluation

        # =========================
        # 停止条件 A：fit 达标
        # =========================
        if evaluation.get("fit") == "good":
            if good_small_fluct_count >= 1:
                action_name = "stop_early_good_stable"
                stop_reason = "early_stop_good_stable"
                step_thought = "拟合已达标且分数波动很小，提前停止。"
            else:
                action_name = "stop_fit_good"
                stop_reason = "fit_reached"
                step_thought = "当前拟合已达标，停止迭代。"

            actions.append(
                {
                    "step": step,
                    "action": action_name,
                    "reason": stop_reason,
                    "combined_score": round(float(combined_score), 4),
                }
            )

            step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0

            history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
            history[-1]["thought"] = _ensure_thought(step_thought, llm_used=False, llm_tool_name="numeric")

            emit_event_fn(
                event_type="upload_tune_step",
                request_id=request_id,
                trace_id=trace_id,
                payload={
                    "step": step,
                    "action": action_name,
                    "fit": evaluation.get("fit"),
                    "error_db": evaluation.get("error_db"),
                    "combined_score": round(float(combined_score), 4),
                    "thought": history[-1]["thought"],
                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                },
            )
            break

        # =========================
        # 停止条件 B：连续无改进
        # =========================
        if no_improve_count >= 3:
            action_name = "stop_early_no_improve"
            stop_reason = "early_stop_no_improve"
            step_thought = "连续多轮无明显改进，提前停止并回滚最佳步。"
            actions.append(
                {
                    "step": step,
                    "action": action_name,
                    "reason": stop_reason,
                    "combined_score": round(float(combined_score), 4),
                }
            )
            step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
            history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
            history[-1]["thought"] = _ensure_thought(step_thought, llm_used=False, llm_tool_name="numeric")
            emit_event_fn(
                event_type="upload_tune_step",
                request_id=request_id,
                trace_id=trace_id,
                payload={
                    "step": step,
                    "action": action_name,
                    "fit": evaluation.get("fit"),
                    "error_db": evaluation.get("error_db"),
                    "combined_score": round(float(combined_score), 4),
                    "thought": history[-1]["thought"],
                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                },
            )
            break

        # =========================
        # 生成下一步 profile
        # =========================
        llm_tool_name = "numeric"
        llm_tool_args = {}
        llm_error_code = None

        # 优先走 LLM（若启用且不在冷却期）
        if use_llm and llm_cooldown_left <= 0:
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
        else:
            # 冷却期或关闭 LLM：数值步进
            next_profile = _call_numeric_step_compat(
                numeric_step_fn, profile, features, target_center, history
            )
            if use_llm and llm_cooldown_left > 0:
                llm_cooldown_left -= 1
                step_thought = f"LLM 冷却中，数值公式调参：error_db={evaluation.get('error_db')}"
            else:
                step_thought = f"数值公式调参：error_db={evaluation.get('error_db')}"
            llm_tool_name = "numeric"
            llm_tool_args = {}
            llm_error_code = None

        step_thought = _ensure_thought(step_thought, llm_used=step_llm_used, llm_tool_name=llm_tool_name)
        history[-1]["thought"] = step_thought
        history[-1]["llm_used"] = step_llm_used

        # =========================
        # LLM 健壮性治理：连续异常触发冷却
        # =========================
        if llm_error_code in llm_invalid_error_codes:
            llm_invalid_count += 1
            if llm_invalid_count >= 2:
                llm_cooldown_left = 2
        elif step_llm_used:
            llm_invalid_count = 0

        # =========================
        # 停止条件 C：LLM 主动 finish
        # =========================
        if use_llm and llm_tool_name == "finish":
            action_name = "stop_llm_finish"
            stop_reason = "llm_finish"
            actions.append(
                {
                    "step": step,
                    "action": action_name,
                    "tool": llm_tool_name,
                    "reason": str(llm_tool_args.get("reason", "LLM 主动判断达标")),
                    "thought": step_thought,
                    "llm_used": step_llm_used,
                    "error_code": llm_error_code,
                    "combined_score": round(float(combined_score), 4),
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
                    "combined_score": round(float(combined_score), 4),
                    "thought": step_thought,
                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                    "error_code": llm_error_code,
                },
            )
            break

        # 判断 profile 是否有显著变化
        changed = _profile_changed_significantly(profile, next_profile)

        # =========================
        # 停止条件 D：profile 无变化
        # =========================
        if not changed:
            # 特殊策略：首步 LLM 没变化，强制数值 fallback 一次
            if step == 1:
                forced_numeric = _call_numeric_step_compat(
                    numeric_step_fn, profile, features, target_center, history
                )
                forced_changed = _profile_changed_significantly(profile, forced_numeric)
                if forced_changed:
                    forced_numeric_count += 1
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

                    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
                    if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
                        time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
                        step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
                    history[-1]["step_elapsed_ms"] = round(step_elapsed_ms, 2)
                    history[-1]["thought"] = "首步LLM无变化，已切换数值步进。"

                    emit_event_fn(
                        event_type="upload_tune_step",
                        request_id=request_id,
                        trace_id=trace_id,
                        payload={
                            "step": step,
                            "action": "fallback_numeric_update",
                            "fit": evaluation.get("fit"),
                            "error_db": evaluation.get("error_db"),
                            "combined_score": round(float(combined_score), 4),
                            "thought": "首步LLM无变化，已切换数值步进。",
                            "step_elapsed_ms": round(step_elapsed_ms, 2),
                            "error_code": llm_error_code,
                        },
                    )
                    continue

            action_name = "stop_no_profile_change"
            stop_reason = "profile_converged"

            # 若误差仍较大但 profile 不再变化，判为触达参数边界
            error_db = evaluation.get("error_db")
            if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
                action_name = "stop_profile_limit_reached"
                stop_reason = "profile_limit_reached"

            actions.append(
                {
                    "step": step,
                    "action": action_name,
                    "reason": stop_reason,
                    "thought": step_thought,
                    "llm_used": step_llm_used,
                    "error_code": llm_error_code,
                    "combined_score": round(float(combined_score), 4),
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
                    "combined_score": round(float(combined_score), 4),
                    "thought": step_thought,
                    "step_elapsed_ms": round(step_elapsed_ms, 2),
                    "error_code": llm_error_code,
                },
            )
            break

        # =========================
        # 正常更新 profile，进入下一轮
        # =========================
        action_name = llm_tool_name if use_llm and step_llm_used else "numeric_update"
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
                "combined_score": round(float(combined_score), 4),
                "thought": step_thought,
                "llm_used": step_llm_used,
                "step_elapsed_ms": round(step_elapsed_ms, 2),
                "error_code": llm_error_code,
            },
        )

    # =========================
    # 最佳步回滚
    # =========================
    if best_step > 0 and best_step != len(history):
        actions.append(
            {
                "step": len(history),
                "action": "rollback_to_best",
                "reason": "best_checkpoint_selected",
                "best_step": int(best_step),
                "best_score": round(float(best_score), 4) if np.isfinite(best_score) else None,
            }
        )
        profile = dict(best_profile)
        applied = best_applied
        if best_features is not None:
            final_features = best_features
        if best_evaluation is not None:
            final_evaluation = best_evaluation

    total_elapsed_ms = (time.perf_counter() - started_at) * 1000.0

    # 广播完成事件
    emit_event_fn(
        event_type="upload_tune_completed",
        request_id=request_id,
        trace_id=trace_id,
        payload={
            "steps": len(history),
            "fit": final_evaluation.get("fit") if final_evaluation else None,
            "best_score": round(float(best_score), 4) if np.isfinite(best_score) else None,
            "best_step": int(best_step),
            "stop_reason": stop_reason,
            "total_elapsed_ms": round(total_elapsed_ms, 2),
            "llm_invalid_count": int(llm_invalid_count),
            "forced_numeric_count": int(forced_numeric_count),
        },
    )

    return {
        "applied_audio": applied,
        "profile": profile,
        "history": history,
        "actions": actions,
        "final_features": final_features,
        "final_evaluation": final_evaluation,
        "best_score": float(best_score) if np.isfinite(best_score) else None,
        "best_step": int(best_step),
        "steps": steps,
        "step_min_ms": step_min_ms,
        "stop_reason": stop_reason,
        "total_elapsed_ms": total_elapsed_ms,
        "agent_debug": {
            "llm_invalid_count": int(llm_invalid_count),
            "forced_numeric_count": int(forced_numeric_count),
            "llm_cooldown_left": int(max(0, llm_cooldown_left)),
        },
    }
