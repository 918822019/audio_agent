from __future__ import annotations

from typing import Any, Callable
import numpy as np
import time


def _to_float(value: Any) -> float | None:
    """
    将任意输入安全转换为“有限浮点数”。

    设计动机：
    - 调音流程会把特征值/评估值写入 history、actions，并参与排序与事件上报；
    - 若出现 NaN/Inf，常见后果是比较运算失真、JSON 序列化失败或前端展示异常；
    - 因此在关键数值入口统一做“可解析 + 有限值”校验，避免脏数据扩散。

    返回约定：
    - 成功且 finite：返回 float
    - 失败或非 finite：返回 None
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
    计算多目标综合评分（越低越好），用于“跨步可比较”的统一优化目标。

    为什么要有 combined_score：
    - 仅看 error_db（响度误差）会忽略动态和峰值安全；
    - 仅看峰值又会牺牲目标响度；
    - 因此采用加权和，把“主目标 + 约束目标”映射到单标量，便于：
      1) 挑选 best checkpoint；
      2) 触发“连续无改进”早停；
      3) 终止后执行回滚到最佳步。

    当前三项：
    1) loudness_term = |error_db|                         （主目标）
    2) dynamic_term  = max(dynamic_span_db - 18, 0)      （超阈值才惩罚）
    3) peak_term     = peak_db > -1 时的超限量           （削波风险）

    权重选择（经验型启发）：
    - w_loudness = 1.0：保持响度拟合为主驱动；
    - w_dynamic  = 0.4：动态约束次优先级，避免过度压缩；
    - w_peak     = 8.0：峰值越界风险高，需强惩罚快速拉回安全区。

    容错策略：
    - 优先使用 evaluation.error_db（评估层若有更权威定义）；
    - 若缺失则使用 target_center - avg_rms_db 自算；
    - 若连 rms 都缺失，给大惩罚 60.0，促使流程尽快离开异常输入状态。
    """
    w_loudness = 1.0
    w_dynamic = 0.4
    w_peak = 8.0

    # 从特征中读取核心量，统一转为“可比较”的有限浮点。
    rms_db = _to_float(features.get("avg_rms_db"))
    peak_db = _to_float(features.get("peak_db"))
    dynamic_span_db = _to_float(features.get("dynamic_span_db"))

    # error_db 优先取评估器输出（可能包含更复杂规则），否则退化到目标-实测。
    error_db = _to_float(evaluation.get("error_db"))
    if error_db is None:
        if rms_db is not None:
            error_db = float(target_center) - rms_db
        else:
            # 输入链路异常时施加强惩罚，让优化器把这类步判定为“明显差”。
            error_db = 60.0

    # 响度项以绝对误差度量，避免“正负抵消”。
    loudness_term = abs(float(error_db))

    # 动态项采用“阈值以上惩罚”，阈值内不额外干预，减少对正常动态的过拟合。
    dynamic_term = 0.0
    if dynamic_span_db is not None and dynamic_span_db > 18.0:
        dynamic_term = dynamic_span_db - 18.0

    # 峰值项同样使用“超限量”思想；> -1 dBFS 时逐步加罚。
    peak_term = 0.0
    if peak_db is not None and peak_db > -1.0:
        # 例：peak=-0.5 => 超限 0.5
        peak_term = peak_db + 1.0

    # 线性可解释的加权和：便于调权、调试与在线观测。
    score = w_loudness * loudness_term + w_dynamic * dynamic_term + w_peak * peak_term
    return float(score)


def _relative_improve(prev_best: float, current: float) -> float:
    """
    计算相对改善率：(prev_best - current) / |prev_best|。

    解释：
    - > 0：当前分数更低，表示改善；
    - < 0：当前分数更高，表示退化；
    - 绝对值越大，变化越剧烈。

    设计原因：
    - 绝对分差在不同量级下可比性差（例如 100->99 与 2->1）；
    - 相对改善率可统一“变化强度”尺度，用于“good 状态下微波动早停”。

    数值防护：
    - prev_best 非有限时，返回 1.0 视作“可接受改善”；
    - 分母下限 1e-9，避免除零和异常放大。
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
    判断前后 profile 是否发生“显著变化”。

    为什么需要“显著变化”而非“严格不等”：
    - 浮点优化中常见微小抖动（例如 1e-12 级差异）；
    - 若把微抖动当成有效更新，会导致无意义迭代、日志噪声和前端误导；
    - 因此为关键参数设置工程阈值，低于阈值视为“未变化”。

    参数阈值解释（经验值）：
    - gain / threshold：0.05 dB 级别，一般已低于可感知影响；
    - ratio：0.02，避免压缩比细微波动导致循环；
    - eq：0.03 dB，过滤数值噪声。

    返回：
    - True：至少一个关键维度变化超过阈值（可继续迭代）
    - False：可视为收敛或触及边界
    """

    def _f(d: dict[str, Any], k: str, default: float) -> float:
        """
        内部安全读取器：把 profile 字段转换成 float。
        作用：即使字段缺失或类型异常，也能回退默认值，保证比较流程不抛错。
        """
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
    兼容 numeric_step_fn 的新旧函数签名。

    背景：
    - 新版本期望接收 history（用于“带记忆”的策略）；
    - 旧版本未定义 history 参数；
    - 编排层需在不破坏旧实现的前提下平滑升级。

    策略：
    1) 先按新版调用（显式传 history）；
    2) 若 TypeError 且明确是“unexpected keyword argument 'history'”，
       则降级为旧版调用；
    3) 其他 TypeError 继续抛出，避免掩盖真实 bug。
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
    统一保障“每一步都有可展示 thought 文本”。

    设计目的：
    - 前端时间线和日志系统通常直接展示 thought；
    - 若为空，需要前端兜底会增加多端复杂度；
    - 因此在编排层统一填补，确保可观察性一致。

    规则：
    - 输入非空字符串：原样使用；
    - LLM 路径为空：返回“LLM 未返回推理过程...”；
    - 数值路径为空：返回“数值公式调参。”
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
    """计算单步耗时并执行最小时长钳制，返回保留两位小数的毫秒值。"""
    step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    if step_min_ms > 0 and step_elapsed_ms < step_min_ms:
        time.sleep((step_min_ms - step_elapsed_ms) / 1000.0)
        step_elapsed_ms = (time.perf_counter() - step_started_at) * 1000.0
    return round(step_elapsed_ms, 2)


def _emit_upload_tune_step(
    *,
    emit_event_fn: Callable[..., None],
    request_id: str,
    trace_id: str,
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
    """统一发送 `upload_tune_step` 事件，按调用方要求控制可选字段。"""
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

    emit_event_fn(
        event_type="upload_tune_step",
        request_id=request_id,
        trace_id=trace_id,
        payload=payload,
    )


def _finalize_step_and_emit(
    *,
    history: list[dict[str, Any]],
    step_started_at: float,
    step_min_ms: int,
    thought: str,
    emit_event_fn: Callable[..., None],
    request_id: str,
    trace_id: str,
    step: int,
    action: str,
    evaluation: dict[str, Any],
    combined_score: float,
    llm_used: bool | None = None,
    error_code: Any = None,
    include_llm_used: bool = False,
    include_error_code: bool = False,
) -> float:
    """统一处理单步收尾：补齐 history 耗时/思路并发送 step 事件。"""
    step_elapsed_ms = _compute_step_elapsed_ms(step_started_at, step_min_ms)
    history[-1]["step_elapsed_ms"] = step_elapsed_ms
    history[-1]["thought"] = thought
    if llm_used is not None:
        history[-1]["llm_used"] = bool(llm_used)

    _emit_upload_tune_step(
        emit_event_fn=emit_event_fn,
        request_id=request_id,
        trace_id=trace_id,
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
    emit_event_fn: Callable[..., None],
    request_id: str,
    trace_id: str,
    evaluation: dict[str, Any],
    llm_used: bool | None = None,
    error_code: Any = None,
    include_error_code: bool = False,
    extra_action_fields: dict[str, Any] | None = None,
) -> str:
    """统一处理停止分支：记录 action 并完成当前步收尾事件。"""
    action_item: dict[str, Any] = {
        "step": step,
        "action": action_name,
        "reason": reason,
        "combined_score": round(float(combined_score), 4),
    }
    if extra_action_fields:
        action_item.update(extra_action_fields)
    actions.append(action_item)

    _finalize_step_and_emit(
        history=history,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        thought=thought,
        emit_event_fn=emit_event_fn,
        request_id=request_id,
        trace_id=trace_id,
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
    """集中处理 A/B 两类早停判定，返回 (action, reason, thought)。"""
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
    Agent 调音主编排函数：实现“应用 -> 测量 -> 评估 -> 决策 -> 迭代”的闭环优化。

    核心数据流（单步）：
    1) profile + audio_data --apply_profile_fn--> applied
    2) applied --extract_features_fn--> features
    3) features + target_center --evaluate_step_fn--> evaluation
    4) (features,evaluation) --_compute_combined_score--> combined_score
    5) 决策层依据 fit/score/change 触发停止或生成 next_profile

    关键机制：
    - best checkpoint：在全程保存最优分数对应的 profile/audio/features/evaluation；
    - 多重早停：fit达标、连续无改进、profile收敛/边界、LLM finish；
    - 稳定性治理：LLM 连续异常触发冷却，期间强制走数值步进；
    - 终局回滚：最后一步不一定最佳，必要时 rollback_to_best。

    返回值面向两类消费方：
    - 执行层：applied_audio、profile、final_features/final_evaluation；
    - 可观测层：history、actions、best_score、stop_reason、agent_debug。
    """
    # 对外部入参做钳制，保证运行边界可控：
    # - steps 限制在 [1,12]，防止超长迭代占用资源；
    # - step_min_ms 限制在 [0,2000]，避免极端 sleep 配置。
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    # 初始化 profile（算法起点）。
    profile = default_profile_fn()

    # history：每一步“观测快照”；actions：每一步“决策动作”。
    history: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    # 初始化最终结果占位，确保即便 0 次有效更新也有可返回值。
    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    # 最优 checkpoint 缓存：
    # - best_score 初始为 +inf，任何有效步都可刷新；
    # - best_applied 使用 copy，避免后续引用被覆盖。
    best_score = float("inf")
    best_step = 0
    best_profile = dict(profile)
    best_features: dict[str, Any] | None = None
    best_evaluation: dict[str, Any] | None = None
    best_applied = applied.copy()

    # 早停相关计数器。
    no_improve_count = 0
    good_small_fluct_count = 0
    stop_reason = "max_steps_reached"

    # LLM 稳定性治理状态：
    # - llm_invalid_count：连续异常次数；
    # - llm_cooldown_left：冷却剩余步数（冷却中禁用 LLM）；
    # - forced_numeric_count：记录“首步无变化时强制数值更新”次数。
    llm_invalid_count = 0
    forced_numeric_count = 0
    llm_cooldown_left = 0
    llm_invalid_error_codes = {
        "llm_invalid_tool_name",
        "llm_invalid_tool_args",
        "llm_parse_failed",
    }

    # 仅当显式启用且提供了有效 key 时，才允许进入 LLM 决策路径。
    llm_enabled = bool(use_llm and str(request_api_key or "").strip())

    # 发送开始事件，便于前端/日志建立一次完整调音会话。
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

        # 1) 用当前 profile 处理原始音频，得到当前候选音频。
        applied = apply_profile_fn(audio_data, profile)

        # 2) 从候选音频提取特征（响度、峰值、动态等）。
        features = extract_features_fn(applied, samplerate)

        # 3) 评估当前步与目标中心的匹配度。
        evaluation = evaluate_step_fn(features, target_center)

        # 4) 将多目标压缩为单分数，供排序和早停判断。
        combined_score = _compute_combined_score(
            features=features,
            evaluation=evaluation,
            target_center=target_center,
        )

        action_name = "evaluate"
        step_thought = ""
        step_llm_used = False

        # 5) 更新 best checkpoint。
        prev_best = best_score
        improved = combined_score < best_score
        improve_ratio = _relative_improve(prev_best, combined_score)

        if improved:
            # 当前步更优：刷新最优快照，并重置“无改进”计数。
            best_score = combined_score
            best_step = step
            best_profile = dict(profile)
            best_features = features
            best_evaluation = evaluation
            best_applied = applied.copy()
            no_improve_count = 0
        else:
            # 当前步未改善：累积“连续无改进”。
            no_improve_count += 1

        # 在 fit=good 时，如果改善比例很小，计入“稳定小波动”；
        # 连续出现时可认为已进入收益递减区，提前停止更划算。
        if evaluation.get("fit") == "good":
            if abs(improve_ratio) < 0.01:
                good_small_fluct_count += 1
            else:
                good_small_fluct_count = 0
        else:
            good_small_fluct_count = 0

        # 先把“观测结果”写入 history；
        # thought/elapsed 会在本步决策完成后回填，保证结构稳定。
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

        # 维护“当前终值”，若后续 break，即以本步结果作为 final 基线。
        final_features = features
        final_evaluation = evaluation

        # =========================
        # 停止条件 A/B：达标早停、连续无改进早停
        # =========================
        early_stop = _early_stop_decision(
            evaluation=evaluation,
            good_small_fluct_count=good_small_fluct_count,
            no_improve_count=no_improve_count,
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
                emit_event_fn=emit_event_fn,
                request_id=request_id,
                trace_id=trace_id,
                evaluation=evaluation,
            )
            break

        # =========================
        # 生成下一步 profile
        # =========================
        llm_tool_name = "numeric"
        llm_tool_args = {}
        llm_error_code = None

        # 若启用 LLM 且不在冷却期：优先使用 LLM 决策（策略更灵活）。
        if llm_enabled and llm_cooldown_left <= 0:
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
            # 冷却期或未启用 LLM：回退数值策略，保障系统可持续前进。
            next_profile = _call_numeric_step_compat(
                numeric_step_fn, profile, features, target_center, history
            )
            if llm_enabled and llm_cooldown_left > 0:
                llm_cooldown_left -= 1
                step_thought = (
                    f"LLM 冷却中，数值公式调参：error_db={evaluation.get('error_db')}"
                )
            else:
                step_thought = f"数值公式调参：error_db={evaluation.get('error_db')}"
            llm_tool_name = "numeric"
            llm_tool_args = {}
            llm_error_code = None

        # 统一兜底 thought，防止空文案影响前端展示。
        step_thought = _ensure_thought(
            step_thought, llm_used=step_llm_used, llm_tool_name=llm_tool_name
        )
        history[-1]["thought"] = step_thought
        history[-1]["llm_used"] = step_llm_used

        # =========================
        # LLM 健壮性治理：连续异常触发冷却
        # =========================
        if llm_error_code in llm_invalid_error_codes:
            llm_invalid_count += 1
            # 两次连续异常后冷却 2 步，减少异常抖动对整体收敛的影响。
            if llm_invalid_count >= 2:
                llm_cooldown_left = 2
        elif step_llm_used:
            # 一旦出现成功 LLM 步，重置异常计数（视为恢复健康）。
            llm_invalid_count = 0

        # =========================
        # 停止条件 C：LLM 主动 finish
        # =========================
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
                emit_event_fn=emit_event_fn,
                request_id=request_id,
                trace_id=trace_id,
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

        # 判断 next_profile 相对当前 profile 是否有“实质更新”。
        changed = _profile_changed_significantly(profile, next_profile)

        # =========================
        # 停止条件 D：profile 无变化
        # =========================
        if not changed:
            # 特殊兜底：若首步 LLM 没有有效改动，强制尝试一次数值步进，
            # 以避免“起步即停”造成用户体验不佳。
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

                    _finalize_step_and_emit(
                        history=history,
                        step_started_at=step_started_at,
                        step_min_ms=step_min_ms,
                        thought="首步LLM无变化，已切换数值步进。",
                        emit_event_fn=emit_event_fn,
                        request_id=request_id,
                        trace_id=trace_id,
                        step=step,
                        action="fallback_numeric_update",
                        evaluation=evaluation,
                        combined_score=combined_score,
                        llm_used=False,
                        error_code=llm_error_code,
                        include_error_code=True,
                    )
                    continue

            # 无变化通常意味着收敛；若误差仍大，视为参数边界受限。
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
                emit_event_fn=emit_event_fn,
                request_id=request_id,
                trace_id=trace_id,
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

        # =========================
        # 正常更新 profile，进入下一轮
        # =========================
        action_name = (
            llm_tool_name if llm_enabled and step_llm_used else "numeric_update"
        )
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

        # 控制单步最小耗时，保持可视化节奏稳定。
        # 发出步骤事件：这是前端进度条、步骤列表和调试面板的主要数据源。
        _finalize_step_and_emit(
            history=history,
            step_started_at=step_started_at,
            step_min_ms=step_min_ms,
            thought=step_thought,
            emit_event_fn=emit_event_fn,
            request_id=request_id,
            trace_id=trace_id,
            step=step,
            action=action_name,
            evaluation=evaluation,
            combined_score=combined_score,
            llm_used=step_llm_used,
            error_code=llm_error_code,
            include_llm_used=True,
            include_error_code=True,
        )

    # =========================
    # 最佳步回滚
    # =========================
    # 说明：最终一步不必然是最佳步（例如后几步退化后触发早停），
    # 因此收尾时按 best checkpoint 统一纠偏，确保最终输出质量。
    if best_step > 0 and best_step != len(history):
        actions.append(
            {
                "step": len(history),
                "action": "rollback_to_best",
                "reason": "best_checkpoint_selected",
                "best_step": int(best_step),
                "best_score": (
                    round(float(best_score), 4) if np.isfinite(best_score) else None
                ),
            }
        )
        profile = dict(best_profile)
        applied = best_applied
        if best_features is not None:
            final_features = best_features
        if best_evaluation is not None:
            final_evaluation = best_evaluation

    total_elapsed_ms = (time.perf_counter() - started_at) * 1000.0

    # 广播完成事件，汇总会话结果和关键调试指标。
    emit_event_fn(
        event_type="upload_tune_completed",
        request_id=request_id,
        trace_id=trace_id,
        payload={
            "steps": len(history),
            "fit": final_evaluation.get("fit") if final_evaluation else None,
            "best_score": (
                round(float(best_score), 4) if np.isfinite(best_score) else None
            ),
            "best_step": int(best_step),
            "stop_reason": stop_reason,
            "total_elapsed_ms": round(total_elapsed_ms, 2),
            "llm_invalid_count": int(llm_invalid_count),
            "forced_numeric_count": int(forced_numeric_count),
        },
    )

    # 返回完整结果对象：
    # - 业务结果：applied_audio/profile/final_*
    # - 过程追踪：history/actions
    # - 诊断信息：best_*、stop_reason、agent_debug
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
