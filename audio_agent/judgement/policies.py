# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/judgement/policies.py
from typing import List, Dict, Any
from .context import RuleResult, DecisionContext


# 类 `BasePolicy`：自动注释模板，需补充详细说明（Google 风格）。
class BasePolicy:
    """
    策略基类接口。

    语义：
      - 输入：候选动作列表 + 决策上下文
      - 输出：最终要执行的动作列表（已排序、已过滤）

    子类需要实现 select()。
    """

    def select(self, candidates: List[Any], context: DecisionContext) -> List[Any]:
        """执行 `select` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            candidates (Any): 参数说明。
            context (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        raise NotImplementedError()


# 类 `SimplePolicy`：自动注释模板，需补充详细说明（Google 风格）。
class SimplePolicy(BasePolicy):
    """
    简单策略：按优先级排序并返回最多 N 个动作。

    特点：
      - 逻辑直观，适合作为默认策略；
      - 不考虑 cooldown/capability/history；
      - 兼容两类候选项：
        1) RuleResult
        2) dict（包含 priority 字段）
    """

    def __init__(self, max_actions: int = 3):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            max_actions (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.max_actions = max_actions

    def select(self, candidates: List[Any], context: DecisionContext) -> List[Any]:
        """
        从候选动作中选出优先级最高的前 max_actions 个。

        参数:
          candidates: 候选动作列表（RuleResult 或 dict）
          context: 决策上下文（SimplePolicy 当前不使用，保留接口一致性）

        返回:
          筛选后的候选动作子列表。
        """

        # candidates 既可能是 dict，也可能是 RuleResult 对象
        def key_fn(a: Any) -> int:
            """执行 `key_fn` 相关逻辑。自动生成注释，请校验并补充。
            
            Args:
                a (Any): 参数说明。
            
            Returns:
                Any: 返回值说明。
            """
            if isinstance(a, RuleResult):
                return -a.priority
            if isinstance(a, dict):
                return -int(a.get("priority", 0))
            return 0

        sorted_c = sorted(candidates, key=key_fn)
        return sorted_c[: self.max_actions]


# 类 `ContextAwarePolicy`：自动注释模板，需补充详细说明（Google 风格）。
class ContextAwarePolicy(BasePolicy):
    """
    上下文感知策略（Phase 3-1）。

    相比 SimplePolicy，新增四类治理能力：
      1) cooldown 检查（基于 context.history，避免短时重复动作）
      2) capabilities 过滤（基于 context.hw_info.mcp_capabilities）
      3) 冲突消解（同名 action 仅保留优先级最高者）
      4) 最终按优先级排序并截断 max_actions

    适用场景：
      - 实时控制链路中，动作频繁触发且存在冲突风险；
      - 需要根据硬件能力动态屏蔽某些动作。
    """

    def __init__(
        self,
        max_actions: int = 3,
        default_cooldown_seconds: float = 0.0,
    ):
        # 保护参数下限，避免配置异常
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            max_actions (Any): 参数说明。
            default_cooldown_seconds (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.max_actions = max(1, int(max_actions))
        self.default_cooldown_seconds = max(0.0, float(default_cooldown_seconds))

    def select(self, candidates: List[Any], context: DecisionContext) -> List[Any]:
        """
        执行上下文感知筛选流程。

        流程顺序（顺序有意义）：
          A) 归一化候选为 RuleResult
          B) capabilities 过滤
          C) cooldown 过滤
          D) 同名动作去重（保留最高优先级）
          E) 排序 + 截断

        返回兼容策略：
          - 若输入是 RuleResult 列表，输出 RuleResult 列表；
          - 若输入是 dict 列表，输出 dict(action) 列表。
        """
        if not candidates:
            return []

        # A) 归一化为 RuleResult
        normalized = [self._to_rule_result(x) for x in candidates]
        normalized = [x for x in normalized if x is not None]

        # B) capabilities 过滤
        cap_filtered = [x for x in normalized if self._capability_allowed(x, context)]

        # C) cooldown 过滤
        cooldown_filtered = [
            x for x in cap_filtered if self._cooldown_allowed(x, context)
        ]

        # D) 冲突消解：同 action.name 仅保留优先级最高项
        dedup = self._deduplicate_by_action_name(cooldown_filtered)

        # E) 排序 + 截断
        dedup.sort(key=lambda x: -int(x.priority))
        selected = dedup[: self.max_actions]

        # 输出格式兼容输入格式
        return [
            x if isinstance(candidates[0], RuleResult) else x.action for x in selected
        ]

    def _to_rule_result(self, item: Any) -> RuleResult | None:
        """
        将候选项统一转换为 RuleResult。

        支持输入：
          - RuleResult：直接返回
          - dict：提取 action/priority/cooldown/meta 组装为 RuleResult

        返回:
          RuleResult 或 None（无法识别时）。
        """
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
        """
        检查当前动作是否被硬件能力允许执行。

        支持三种能力描述格式：
          1) {"allowed_actions": ["a","b"]}
          2) {"actions": {"a": true, "b": false}}
          3) {"actions": {"a": {"enabled": true}}}

        兼容策略：
          - 若未声明能力约束，默认放行（避免旧系统被误拦截）。
        """
        action_name = str(rr.action.get("name", "")).strip()
        if not action_name:
            return False

        hw_info = context.hw_info if isinstance(context.hw_info, dict) else {}
        mcp_caps = hw_info.get("mcp_capabilities", {})
        if not isinstance(mcp_caps, dict):
            return True

        # 1) allowed_actions 白名单
        allowed_actions = mcp_caps.get("allowed_actions")
        if isinstance(allowed_actions, list) and allowed_actions:
            return action_name in {str(x) for x in allowed_actions}

        # 2/3) actions map
        actions_map = mcp_caps.get("actions")
        if isinstance(actions_map, dict) and actions_map:
            val = actions_map.get(action_name, None)
            if isinstance(val, bool):
                return val
            if isinstance(val, dict):
                enabled = val.get("enabled")
                if isinstance(enabled, bool):
                    return enabled

        # 未声明 => 默认放行
        return True

    def _cooldown_allowed(self, rr: RuleResult, context: DecisionContext) -> bool:
        """
        检查动作是否通过 cooldown 限制。

        判定逻辑：
          - cooldown <= 0 直接放行；
          - 在 context.history 逆序查找同名动作最后一次执行时间；
          - 若 now - last_ts >= cooldown 则放行，否则拦截。

        历史时间字段兼容：
          timestamp / ts / time
        """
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

        # 无历史记录则放行
        if last_ts is None:
            return True
        # 上下文未给有效当前时间时也放行（避免误杀）
        if now_ts <= 0:
            return True

        return (now_ts - last_ts) >= cooldown

    def _deduplicate_by_action_name(self, items: List[RuleResult]) -> List[RuleResult]:
        """
        对同名动作去重：仅保留优先级最高的一条。

        示例：
          increase_gain(priority=5)
          increase_gain(priority=10)
        -> 仅保留 priority=10
        """
        best: Dict[str, RuleResult] = {}
        for rr in items:
            name = str(rr.action.get("name", "")).strip()
            if not name:
                continue
            cur = best.get(name)
            if cur is None or int(rr.priority) > int(cur.priority):
                best[name] = rr
        return list(best.values())
