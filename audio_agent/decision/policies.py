from typing import List, Dict, Any
from .context import RuleResult, DecisionContext


class BasePolicy:
    """策略接口：接收候选动作并返回最终动作列表。"""

    def select(self, candidates: List[Any], context: DecisionContext) -> List[Any]:
        raise NotImplementedError()


class SimplePolicy(BasePolicy):
    """示例策略：按优先级排序并返回最多 N 个动作（若有 priority 字段）。"""

    def __init__(self, max_actions: int = 3):
        self.max_actions = max_actions

    def select(self, candidates: List[Any], context: DecisionContext) -> List[Any]:
        # candidates can be either dicts or RuleResult objects
        def key_fn(a: Any) -> int:
            if isinstance(a, RuleResult):
                return -a.priority
            if isinstance(a, dict):
                return -int(a.get("priority", 0))
            return 0

        sorted_c = sorted(candidates, key=key_fn)
        return sorted_c[: self.max_actions]


class ContextAwarePolicy(BasePolicy):
    """上下文感知策略（Phase 3-1）。

    能力：
    1) cooldown 检查（基于 context.history）
    2) capabilities 过滤（基于 context.hw_info.mcp_capabilities）
    3) 冲突消解（同名 action 仅保留优先级最高者）
    4) 最终按优先级排序并截断 max_actions
    """

    def __init__(
        self,
        max_actions: int = 3,
        default_cooldown_seconds: float = 0.0,
    ):
        self.max_actions = max(1, int(max_actions))
        self.default_cooldown_seconds = max(0.0, float(default_cooldown_seconds))

    def select(self, candidates: List[Any], context: DecisionContext) -> List[Any]:
        if not candidates:
            return []

        normalized = [self._to_rule_result(x) for x in candidates]
        normalized = [x for x in normalized if x is not None]

        # 1) capabilities 过滤
        cap_filtered = [x for x in normalized if self._capability_allowed(x, context)]

        # 2) cooldown 过滤
        cooldown_filtered = [x for x in cap_filtered if self._cooldown_allowed(x, context)]

        # 3) 冲突消解：同 action.name 仅保留优先级最高项
        dedup = self._deduplicate_by_action_name(cooldown_filtered)

        # 4) 排序 + 截断
        dedup.sort(key=lambda x: -int(x.priority))
        selected = dedup[: self.max_actions]

        return [x if isinstance(candidates[0], RuleResult) else x.action for x in selected]

    def _to_rule_result(self, item: Any) -> RuleResult | None:
        if isinstance(item, RuleResult):
            return item
        if isinstance(item, dict):
            action = dict(item)
            priority = int(action.get("priority", 0))
            cooldown = action.get("cooldown", self.default_cooldown_seconds)
            try:
                cooldown_val = float(cooldown) if cooldown is not None else None
            except Exception:
                cooldown_val = self.default_cooldown_seconds
            meta = action.get("meta", {})
            if not isinstance(meta, dict):
                meta = {}
            return RuleResult(
                rule=str(action.get("rule", "unknown_rule")),
                action=action,
                priority=priority,
                cooldown=cooldown_val,
                meta=meta,
            )
        return None

    def _capability_allowed(self, rr: RuleResult, context: DecisionContext) -> bool:
        action_name = str(rr.action.get("name", "")).strip()
        if not action_name:
            return False

        hw_info = context.hw_info if isinstance(context.hw_info, dict) else {}
        mcp_caps = hw_info.get("mcp_capabilities", {})
        if not isinstance(mcp_caps, dict):
            return True

        # 兼容多种可能结构：
        # 1) {"allowed_actions": ["a","b"]}
        allowed_actions = mcp_caps.get("allowed_actions")
        if isinstance(allowed_actions, list) and allowed_actions:
            return action_name in {str(x) for x in allowed_actions}

        # 2) {"actions": {"a": true, "b": false}}
        actions_map = mcp_caps.get("actions")
        if isinstance(actions_map, dict) and actions_map:
            val = actions_map.get(action_name, None)
            if isinstance(val, bool):
                return val
            if isinstance(val, dict):
                enabled = val.get("enabled")
                if isinstance(enabled, bool):
                    return enabled

        # 未声明则默认放行（保持兼容）
        return True

    def _cooldown_allowed(self, rr: RuleResult, context: DecisionContext) -> bool:
        cooldown = rr.cooldown
        if cooldown is None:
            cooldown = self.default_cooldown_seconds
        try:
            cooldown = float(cooldown)
        except Exception:
            cooldown = self.default_cooldown_seconds
        if cooldown <= 0:
            return True

        action_name = str(rr.action.get("name", "")).strip()
        if not action_name:
            return False

        history = context.history if isinstance(context.history, list) else []
        now_ts = float(getattr(context, "timestamp", 0.0) or 0.0)

        last_ts = None
        for item in reversed(history):
            if not isinstance(item, dict):
                continue
            h_action = item.get("action")
            h_name = None
            if isinstance(h_action, dict):
                h_name = h_action.get("name")
            elif isinstance(h_action, str):
                h_name = h_action
            if str(h_name) != action_name:
                continue

            ts = item.get("timestamp", item.get("ts", item.get("time")))
            try:
                ts_val = float(ts)
                last_ts = ts_val
                break
            except Exception:
                continue

        if last_ts is None:
            return True
        if now_ts <= 0:
            return True

        return (now_ts - last_ts) >= cooldown

    def _deduplicate_by_action_name(self, items: List[RuleResult]) -> List[RuleResult]:
        best: Dict[str, RuleResult] = {}
        for rr in items:
            name = str(rr.action.get("name", "")).strip()
            if not name:
                continue
            cur = best.get(name)
            if cur is None or int(rr.priority) > int(cur.priority):
                best[name] = rr
        return list(best.values())
