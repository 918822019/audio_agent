from __future__ import annotations

from typing import Any, Callable
import logging
import numpy as np
import time


logger = logging.getLogger(__name__)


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

    rms_db = _to_float(features.get("avg_rms_db"))
    peak_db = _to_float(features.get("peak_db"))
    dynamic_span_db = _to_float(features.get("dynamic_span_db"))

    error_db = _to_float(evaluation.get("error_db"))
    if error_db is None:
        if rms_db is not None:
            error_db = float(target_center) - rms_db
        else:
            error_db = 60.0

    loudness_term = abs(float(error_db))

    dynamic_term = 0.0
    if dynamic_span_db is not None and dynamic_span_db > 18.0:
        dynamic_term = dynamic_span_db - 18.0

    peak_term = 0.0
    if peak_db is not None and peak_db > -1.0:
        peak_term = peak_db + 1.0

    score = w_loudness * loudness_term + w_dynamic * dynamic_term + w_peak * peak_term
    return float(score)


def _relative_improve(prev_best: float, current: float) -> float:
    """
    计算相对改善率：(prev_best - current) / |prev_best|。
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

    判定用途：
    - 防止 LLM 或数值步进给出“视觉上有改动但实际接近 0”的参数更新；
    - 为“首步无变化时强制 numeric fallback”与“收敛停止”提供依据。

    规则：
    - gain_db、compressor_ratio、compressor_threshold_db、eq_low_db、eq_presence_db
      任一参数超过对应阈值即视为显著变化。
    """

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
    兼容 numeric_step_fn 的新旧函数签名。

    背景：
    - 新签名支持 history=...，便于策略利用上下文；
    - 旧签名不接受 history，会抛出 unexpected keyword 参数错误。

    行为：
    - 先按新签名调用；
    - 若检测到“history 参数不支持”的 TypeError，则自动降级旧签名；
    - 其他 TypeError 继续抛出，避免误吞真实错误。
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

    目的：
    - 前端/日志需要稳定展示解释字段；
    - 即使 LLM 未返回 thought，也给出可读兜底文案，便于排障。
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
    计算单步耗时，并保证最小时长下限。

    - 若本步执行过快且 step_min_ms > 0，则 sleep 补足；
    - 返回保留两位小数的毫秒值。
    """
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
    """
    发送单步事件 upload_tune_step。

    说明：
    - include_llm_used / include_error_code 用于控制字段是否出现在 payload，
      以兼容不同消费方对事件 schema 的约束。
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
    """
    统一收尾单步：
    1) 计算并写入 step_elapsed_ms；
    2) 回填 history 的 thought / llm_used；
    3) 发出 upload_tune_step 事件。

    返回：
    - 本步耗时（毫秒）
    """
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
    """
    统一执行“停止当前迭代循环”的动作。

    包含：
    - 记录 action（含原因和分数）；
    - 结束并上报当前 step；
    - 返回 reason，供外层写入 stop_reason。
    """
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
    """
    给出早停决策（若不早停返回 None）。

    规则：
    - fit=good：立即可停；若已连续小波动则使用更明确的 stable 理由；
    - 连续 no_improve>=3：触发 no_improve 早停，后续可回滚最佳步。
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
    Agent 调音主流程（支持 LLM 与 numeric 混合决策）。

    参数说明（核心）：
    - audio_data / samplerate:
      输入音频与采样率。每一步都会基于当前 profile 对原始音频重新 apply。
    - style_id / target_center:
      风格提示与目标中心响度（dB），用于指导 LLM 与评估函数。
    - max_steps / min_step_ms:
      最大步数与单步最小耗时（用于节流 UI 刷新和观察性）。
      函数内部会进行安全夹取：steps∈[1,12]，step_min_ms∈[0,2000]。
    - use_llm / request_api_key:
      是否启用 LLM 及其密钥。二者都满足才会真正开启 LLM 分支。
    - *_fn 回调：
      - apply_profile_fn: 应用参数到音频
      - extract_features_fn: 提取特征
      - evaluate_step_fn: 评估拟合状态
      - numeric_step_fn: 数值策略给下一步参数
      - llm_step_fn: LLM 策略给下一步参数/工具信息
      - default_profile_fn: 生成初始参数
      - emit_event_fn: 对外发送事件

    流程阶段：
    1) 初始化：
       建立 profile、history/actions、最佳 checkpoint、LLM 异常计数器等。
    2) 逐步迭代（for step）：
       a. apply -> feature -> evaluate -> combined_score
       b. 更新 best_* 与 no_improve/good_small_fluct 计数
       c. 先做 early stop 判定（达标稳定 / 连续无改进）
       d. 再选择 LLM 或 numeric 产生 next_profile
       e. 处理 LLM 错误链路（异常、invalid error_code、cooldown）
       f. 若无显著参数变化：首步尝试强制 numeric；否则按收敛停止
       g. 落地 action、更新 profile、上报 step 事件
    3) 结束后处理：
       若最后停在非最佳步，执行 rollback_to_best。
       发送 completed 事件并返回完整调试信息。

    LLM 错误链路机制：
    - llm_invalid_error_codes:
      {"llm_invalid_tool_name","llm_invalid_tool_args","llm_parse_failed"}
      命中会累计 llm_invalid_count。
    - llm_step 异常：
      记录 error_code="llm_step_exception"，并 fallback 到 numeric。
    - 冷却策略：
      invalid/exception 达阈值（>=2）后进入 2 步 cooldown，期间强制 numeric。
    - 恢复策略：
      若后续 LLM 正常输出（step_llm_used=True 且无 invalid），重置 invalid_count。

    返回字段：
    - applied_audio/profile: 最终音频与最终参数（可能是回滚后的最佳参数）
    - history/actions: 每一步观测与决策轨迹（用于审计和排障）
    - final_features/final_evaluation: 最终（或回滚后最佳）评估结果
    - best_score/best_step/stop_reason/total_elapsed_ms: 汇总指标
    - agent_debug: LLM 链路调试计数器
    """
    # 约束运行参数，避免外部输入导致超长循环或不合理延时
    steps = max(1, min(12, int(max_steps)))
    step_min_ms = max(0, min(2000, int(min_step_ms)))

    # 初始 profile（所有后续迭代都从该 profile 不断更新）
    profile = default_profile_fn()

    # history: 面向“每步状态快照”；actions: 面向“每步决策记录”
    history: list[dict[str, Any]] = []
    actions: list[dict[str, Any]] = []

    # 先计算一次基线特征/评估，确保返回结构在异常早停时也完整
    applied = np.asarray(audio_data, dtype=np.float64)
    final_features = extract_features_fn(applied, samplerate)
    final_evaluation = evaluate_step_fn(final_features, target_center)
    started_at = time.perf_counter()

    # best checkpoint：用于“停止后回滚到历史最优”
    best_score = float("inf")
    best_step = 0
    best_profile = dict(profile)
    best_features: dict[str, Any] | None = None
    best_evaluation: dict[str, Any] | None = None
    best_applied = applied.copy()

    # 早停相关状态
    no_improve_count = 0
    good_small_fluct_count = 0
    stop_reason = "max_steps_reached"

    # LLM 错误链路相关状态
    llm_invalid_count = 0
    forced_numeric_count = 0
    llm_cooldown_left = 0
    llm_invalid_error_codes = {
        "llm_invalid_tool_name",
        "llm_invalid_tool_args",
        "llm_parse_failed",
    }

    # 仅当显式 use_llm 且 api_key 非空时，才真正启用 LLM
    llm_enabled = bool(use_llm and str(request_api_key or "").strip())

    logger.info(
        "run_agent_tuning start request_id=%s trace_id=%s filename=%s steps=%s samplerate=%s samples=%s llm_enabled=%s use_llm=%s has_api_key=%s",
        request_id,
        trace_id,
        filename,
        steps,
        int(samplerate),
        int(np.asarray(audio_data).size),
        llm_enabled,
        bool(use_llm),
        bool(str(request_api_key or "").strip()),
    )

    # 对外广播任务开始事件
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

    # 主迭代循环：每一轮代表一次“评估 + 决策 + 应用”
    for step in range(1, steps + 1):
        step_started_at = time.perf_counter()
        logger.debug(
            "step=%s begin request_id=%s trace_id=%s llm_enabled=%s llm_cooldown_left=%s",
            step,
            request_id,
            trace_id,
            llm_enabled,
            llm_cooldown_left,
        )

        # 1) 按当前 profile 处理音频并提取指标
        applied = apply_profile_fn(audio_data, profile)
        features = extract_features_fn(applied, samplerate)
        evaluation = evaluate_step_fn(features, target_center)

        # 2) 转成可比较的单一优化目标
        combined_score = _compute_combined_score(
            features=features,
            evaluation=evaluation,
            target_center=target_center,
        )

        # 本步默认值（后续可能被 LLM 或早停逻辑覆盖）
        action_name = "evaluate"
        step_thought = ""
        step_llm_used = False

        # 3) 更新 best checkpoint 与无改进计数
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

        logger.debug(
            "step=%s eval fit=%s error_db=%s combined_score=%.4f improved=%s improve_ratio=%.6f best_score=%.4f best_step=%s no_improve_count=%s",
            step,
            evaluation.get("fit"),
            evaluation.get("error_db"),
            float(combined_score),
            improved,
            float(improve_ratio),
            float(best_score) if np.isfinite(best_score) else float("inf"),
            best_step,
            no_improve_count,
        )

        # good 且波动很小，累积稳定计数用于更温和/更解释性的早停理由
        if evaluation.get("fit") == "good":
            if abs(improve_ratio) < 0.01:
                good_small_fluct_count += 1
            else:
                good_small_fluct_count = 0
        else:
            good_small_fluct_count = 0

        # 记录本步基础快照（后续会回填 thought/耗时/llm_used）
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

        # 更新“当前最终态”，若后续 break 则直接作为输出
        final_features = features
        final_evaluation = evaluation

        # 4) 优先早停判定（达标或无改进），避免不必要的下一步决策开销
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
            logger.info(
                "step=%s early_stop action=%s reason=%s fit=%s error_db=%s combined_score=%.4f",
                step,
                action_name,
                stop_reason,
                evaluation.get("fit"),
                evaluation.get("error_db"),
                float(combined_score),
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

        # 默认按 numeric 分支初始化（若进入 LLM 成功则覆盖）
        llm_tool_name = "numeric"
        llm_tool_args = {}
        llm_error_code = None

        # 5) 决策下一步 profile：LLM（可用且未冷却）优先，否则 numeric
        if llm_enabled and llm_cooldown_left <= 0:
            logger.debug("step=%s try llm_step", step)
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

                logger.info(
                    "step=%s llm_result llm_used=%s tool=%s error_code=%s tool_args=%s",
                    step,
                    step_llm_used,
                    llm_tool_name,
                    llm_error_code,
                    llm_tool_args,
                )
            except Exception:
                # LLM 异常：立即降级 numeric，并记录 exception 型错误码
                logger.exception(
                    "step=%s llm_step exception; fallback to numeric", step
                )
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
                llm_invalid_count += 1
                # 异常累计到阈值，进入冷却窗口
                if llm_invalid_count >= 2:
                    llm_cooldown_left = 2
                    logger.warning(
                        "step=%s llm exception threshold reached, enter cooldown=%s",
                        step,
                        llm_cooldown_left,
                    )
        else:
            # LLM 不可用/冷却中：直接 numeric
            next_profile = _call_numeric_step_compat(
                numeric_step_fn, profile, features, target_center, history
            )
            if llm_enabled and llm_cooldown_left > 0:
                llm_cooldown_left -= 1
                step_thought = (
                    f"LLM 冷却中，数值公式调参：error_db={evaluation.get('error_db')}"
                )
                logger.warning(
                    "step=%s llm cooldown active, fallback numeric, cooldown_left_after=%s",
                    step,
                    llm_cooldown_left,
                )
            else:
                step_thought = f"数值公式调参：error_db={evaluation.get('error_db')}"
            llm_tool_name = "numeric"
            llm_tool_args = {}
            llm_error_code = None

        # thought 兜底，保证 UI/日志总有解释文本
        step_thought = _ensure_thought(
            step_thought, llm_used=step_llm_used, llm_tool_name=llm_tool_name
        )
        history[-1]["thought"] = step_thought
        history[-1]["llm_used"] = step_llm_used

        # 6) LLM invalid 错误码处理：累计 -> 冷却；恢复成功则清零
        if llm_error_code in llm_invalid_error_codes:
            llm_invalid_count += 1
            logger.warning(
                "step=%s llm invalid error_code=%s invalid_count=%s",
                step,
                llm_error_code,
                llm_invalid_count,
            )
            if llm_invalid_count >= 2:
                llm_cooldown_left = 2
                logger.warning(
                    "step=%s llm invalid threshold reached, enter cooldown=%s",
                    step,
                    llm_cooldown_left,
                )
        elif step_llm_used:
            if llm_invalid_count > 0:
                logger.info(
                    "step=%s llm recovered, reset invalid_count from %s to 0",
                    step,
                    llm_invalid_count,
                )
            llm_invalid_count = 0

        # 7) LLM 主动 finish 工具：尊重其终止意图
        if llm_enabled and llm_tool_name == "finish":
            action_name = "stop_llm_finish"
            stop_reason = "llm_finish"
            logger.info(
                "step=%s llm requested finish reason=%s thought=%s",
                step,
                str(llm_tool_args.get("reason", "LLM 主动判断达标")),
                step_thought,
            )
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

        # 8) 检测本步是否产生了“足够显著”的参数变化
        changed = _profile_changed_significantly(profile, next_profile)

        if not changed:
            logger.info(
                "step=%s no significant profile change llm_used=%s tool=%s error_code=%s",
                step,
                step_llm_used,
                llm_tool_name,
                llm_error_code,
            )
            # 特判：首步若 LLM 没改动，强制尝试 numeric，避免“一上来就停”
            if step == 1:
                forced_numeric = _call_numeric_step_compat(
                    numeric_step_fn, profile, features, target_center, history
                )
                forced_changed = _profile_changed_significantly(profile, forced_numeric)
                if forced_changed:
                    forced_numeric_count += 1
                    logger.warning(
                        "step=%s first-step llm no-change, force numeric update count=%s",
                        step,
                        forced_numeric_count,
                    )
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

            # 非首步或强制 numeric 仍无变化：按收敛/能力边界停止
            action_name = "stop_no_profile_change"
            stop_reason = "profile_converged"

            error_db = evaluation.get("error_db")
            if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
                action_name = "stop_profile_limit_reached"
                stop_reason = "profile_limit_reached"

            logger.info(
                "step=%s stop because no-change action=%s reason=%s error_db=%s",
                step,
                action_name,
                stop_reason,
                error_db,
            )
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

        # 9) 有变化：记录 action 并推进到下一 profile
        action_name = (
            llm_tool_name if llm_enabled and step_llm_used else "numeric_update"
        )
        logger.debug(
            "step=%s apply next_profile action=%s llm_used=%s error_code=%s",
            step,
            action_name,
            step_llm_used,
            llm_error_code,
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

        # 统一收尾本步并发出 step 事件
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

    # 10) 循环结束后：若停在非最优步，回滚到 best checkpoint
    if best_step > 0 and best_step != len(history):
        logger.info(
            "rollback to best checkpoint best_step=%s current_steps=%s best_score=%.4f",
            best_step,
            len(history),
            float(best_score),
        )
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

    logger.info(
        "run_agent_tuning completed request_id=%s trace_id=%s steps=%s stop_reason=%s fit=%s best_step=%s best_score=%s llm_invalid_count=%s forced_numeric_count=%s total_elapsed_ms=%.2f",
        request_id,
        trace_id,
        len(history),
        stop_reason,
        final_evaluation.get("fit") if final_evaluation else None,
        int(best_step),
        round(float(best_score), 4) if np.isfinite(best_score) else None,
        int(llm_invalid_count),
        int(forced_numeric_count),
        float(total_elapsed_ms),
    )

    # 广播完成事件，供调用侧展示最终状态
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

    # 返回完整结果与调试上下文，便于上层 API/测试断言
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
