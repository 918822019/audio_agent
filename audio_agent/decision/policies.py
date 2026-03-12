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
