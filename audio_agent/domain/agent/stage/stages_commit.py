"""Agent 调参阶段：提交决策与停止处理。"""

from __future__ import annotations

from typing import Any, Callable

from .stages_eventing import finalize_step_and_collect_event, stop_iteration
from ..helpers import call_numeric_step_compat, profile_changed_significantly
from ..types import CounterState


def stage_commit_or_stop(
    *,
    step: int,  # 当前迭代步数
    llm_enabled: bool,  # 是否启用 LLM 决策
    target_center: float,  # 目标中心值（用于数值步进）
    profile: dict[str, float],  # 当前参数配置
    features: dict[str, Any],  # 特征数据
    evaluation: dict[str, Any],  # 评估结果
    combined_score: float,  # 综合得分
    step_started_at: float,  # 本步开始时间戳
    step_min_ms: int,  # 最小步长时间（毫秒）
    history: list[dict[str, Any]],  # 历史记录
    actions: list[dict[str, Any]],  # 动作记录列表
    domain_events: list[dict[str, Any]],  # 领域事件列表
    counters: CounterState,  # 计数器状态
    numeric_step_fn: Callable[..., dict[str, float]],  # 数值步进函数
    decision_candidate: dict[str, Any],  # 决策候选对象（包含 LLM 或数值策略的决策结果）
) -> dict[str, Any]:  # 返回包含新 profile、停止原因和停止标志的字典
    """阶段四：应用本步决策，产出新 profile 或触发停止。

    Args:
        step: 当前迭代步数
        llm_enabled: 是否启用 LLM 决策
        target_center: 目标中心值（用于数值步进）
        profile: 当前参数配置
        features: 特征数据
        evaluation: 评估结果
        combined_score: 综合得分
        step_started_at: 本步开始时间戳
        step_min_ms: 最小步长时间（毫秒）
        history: 历史记录
        actions: 动作记录列表
        domain_events: 领域事件列表
        counters: 计数器状态
        numeric_step_fn: 数值步进函数
        decision_candidate: 决策候选对象，包含 step_reasoning、step_llm_used、llm_tool_name、
            llm_tool_args、llm_error_code、next_profile、decision_source 等字段

    Returns:
        dict: 包含以下字段：
            - profile: 新的参数配置（如果未停止）或原配置（如果停止）
            - stop_reason: 停止原因（如果停止），否则为 None
            - stopped: 是否已停止的标志
    """

    # 从决策候选对象中提取关键字段
    step_reasoning = decision_candidate["step_reasoning"]
    step_llm_used = decision_candidate["step_llm_used"]
    llm_tool_name = decision_candidate["llm_tool_name"]
    llm_tool_args = decision_candidate["llm_tool_args"]
    llm_error_code = decision_candidate["llm_error_code"]
    next_profile = decision_candidate["next_profile"]
    decision_source = decision_candidate.get("decision_source", "numeric")

    # LLM 显式 finish：直接停止
    if llm_enabled and llm_tool_name == "finish":
        stop_reason = stop_iteration(
            actions=actions,
            history=history,
            step=step,
            action_name="stop_llm_finish",
            reason="llm_finish",
            combined_score=combined_score,
            thought=step_reasoning,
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
                "thought": step_reasoning,
                "llm_used": step_llm_used,
                "error_code": llm_error_code,
                "decision_source": "llm",
            },
        )
        # LLM 主动完成，返回原 profile 并标记停止
        return {
            "profile": profile,  # 保持原 profile 不变
            "stop_reason": stop_reason,  # 停止原因：llm_finish
            "stopped": True,  # 标记为已停止
        }

    changed = profile_changed_significantly(profile, next_profile)
    if not changed:
        # 首步无变化：强制 numeric 再尝试一次，避免"假收敛"
        if step == 1:
            # 调用兼容层数值步进函数，获取强制更新后的 profile
            forced_numeric = call_numeric_step_compat(
                numeric_step_fn,
                profile,
                features,
                target_center,
                history,
            )
            if profile_changed_significantly(profile, forced_numeric):
                # 记录强制数值回退的计数器
                counters.forced_numeric_count += 1
                # 记录回退动作到 actions 列表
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
                        "user_prompt": history[-1].get("user_prompt", ""),
                        "decision_source": "fallback",
                    }
                )
                # 完成本步并收集领域事件
                finalize_step_and_collect_event(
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
                return {
                    "profile": forced_numeric,  # 使用强制数值更新后的 profile
                    "stop_reason": None,  # 未停止
                    "stopped": False,  # 继续迭代
                }

        # 非首步或强制后仍无变化：按收敛/触顶停止
        action_name = "stop_no_profile_change"
        stop_reason = "profile_converged"
        # 检查误差是否超过阈值，若超过则更改为触顶停止原因
        error_db = evaluation.get("error_db")
        if isinstance(error_db, (int, float)) and abs(float(error_db)) > 2.0:
            action_name = "stop_profile_limit_reached"
            stop_reason = "profile_limit_reached"

        stop_reason = stop_iteration(
            actions=actions,
            history=history,
            step=step,
            action_name=action_name,
            reason=stop_reason,
            combined_score=combined_score,
            thought=step_reasoning,
            step_started_at=step_started_at,
            step_min_ms=step_min_ms,
            event_sink=domain_events,
            evaluation=evaluation,
            llm_used=step_llm_used,
            error_code=llm_error_code,
            include_error_code=True,
            extra_action_fields={
                "thought": step_reasoning,
                "llm_used": step_llm_used,
                "error_code": llm_error_code,
                "user_prompt": history[-1].get("user_prompt", ""),
                "decision_source": decision_source,
            },
        )
        # Profile 无变化且无法恢复，按收敛或触顶停止
        return {
            "profile": profile,  # 保持原 profile 不变
            "stop_reason": stop_reason,  # 停止原因：profile_converged 或 profile_limit_reached
            "stopped": True,  # 标记为已停止
        }

    # 有改动：正常提交本步
    action_name = llm_tool_name if llm_enabled and step_llm_used else "numeric_update"
    # 记录本步动作到 actions 列表
    actions.append(
        {
            "step": step,
            "action": action_name,
            "tool": llm_tool_name,
            "tool_args": llm_tool_args,
            "from": dict(profile),
            "to": dict(next_profile),
            "error_db": evaluation.get("error_db"),
            "thought": step_reasoning,
            "llm_used": step_llm_used,
            "error_code": llm_error_code,
            "combined_score": round(float(combined_score), 4),
            "user_prompt": history[-1].get("user_prompt", ""),
            "decision_source": decision_source,
        }
    )

    # 完成本步并收集领域事件
    finalize_step_and_collect_event(
        history=history,
        step_started_at=step_started_at,
        step_min_ms=step_min_ms,
        thought=step_reasoning,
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

    return {
        "profile": next_profile,  # 使用更新后的 profile
        "stop_reason": None,  # 未停止
        "stopped": False,  # 继续迭代
    }
