from typing import List, Dict, Any


class BasePolicy:
    """策略接口：接收候选动作并返回最终动作列表。"""

    def select(
        self, candidates: List[Dict[str, Any]], metrics: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        raise NotImplementedError()


class SimplePolicy(BasePolicy):
    """示例策略：按优先级排序并返回最多 N 个动作（若有 priority 字段）。"""

    def __init__(self, max_actions: int = 3):
        self.max_actions = max_actions

    def select(
        self, candidates: List[Dict[str, Any]], metrics: Dict[str, Any]
    ) -> List[Dict[str, Any]]:
        # 支持 'priority' 字段，缺省为 0
        sorted_c = sorted(candidates, key=lambda a: -a.get("priority", 0))
        return sorted_c[: self.max_actions]
