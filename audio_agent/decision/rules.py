from typing import Callable, Any, Dict, List, Optional
from .context import RuleResult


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

    def evaluate_with_result(self, metrics: Dict[str, Any]) -> Optional[RuleResult]:
        """If predicate matches, return a RuleResult; otherwise return None."""
        try:
            ok = bool(self.predicate(metrics))
        except Exception:
            ok = False
        if not ok:
            return None
        action = (
            dict(self.action)
            if isinstance(self.action, dict)
            else {"name": str(self.action)}
        )
        priority = int(action.get("priority", 0))
        cooldown = action.get("cooldown")
        meta = (
            action.get("meta", {}) if isinstance(action.get("meta", {}), dict) else {}
        )
        return RuleResult(
            rule=self.name,
            action=action,
            priority=priority,
            cooldown=cooldown,
            meta=meta,
        )


class RuleSet:
    def __init__(self, rules: List[Rule] = None):
        self.rules = list(rules or [])

    def add(self, rule: Rule):
        self.rules.append(rule)

    def evaluate(self, metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        # backward-compatible: return list of action dicts
        actions = []
        for r in self.rules:
            if r.evaluate(metrics):
                actions.append({"rule": r.name, **r.action})
        return actions

    def evaluate_results(self, metrics: Dict[str, Any]) -> List[RuleResult]:
        """Return structured RuleResult objects for triggered rules."""
        results: List[RuleResult] = []
        for r in self.rules:
            res = r.evaluate_with_result(metrics)
            if res is not None:
                results.append(res)
        return results
