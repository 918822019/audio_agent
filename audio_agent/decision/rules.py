from typing import Callable, Any, Dict, List


class Rule:
    """简单规则：当 predicate(metrics) 为 True 时返回一个 action dict。"""

    def __init__(
        self,
        name: str,
        predicate: Callable[[Dict[str, Any]], bool],
        action: Dict[str, Any],
    ):
        self.name = name
        self.predicate = predicate
        self.action = action

    def evaluate(self, metrics: Dict[str, Any]) -> bool:
        try:
            return bool(self.predicate(metrics))
        except Exception:
            return False


class RuleSet:
    def __init__(self, rules: List[Rule] = None):
        self.rules = list(rules or [])

    def add(self, rule: Rule):
        self.rules.append(rule)

    def evaluate(self, metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        actions = []
        for r in self.rules:
            if r.evaluate(metrics):
                actions.append({"rule": r.name, **r.action})
        return actions
