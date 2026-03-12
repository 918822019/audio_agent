from typing import Dict, Any, List
from .rules import RuleSet
from .policies import BasePolicy, SimplePolicy
from .actions import ActionExecutor


class DecisionEngine:
    """决策引擎：接收监测指标并根据规则与策略输出动作。"""

    def __init__(
        self,
        rules: RuleSet = None,
        policy: BasePolicy = None,
        executor: ActionExecutor = None,
    ):
        self.rules = rules or RuleSet()
        self.policy = policy or SimplePolicy()
        self.executor = executor or ActionExecutor()

    def process(self, metrics: Dict[str, Any]) -> List[Any]:
        # 评估规则集，产生候选动作
        candidates = self.rules.evaluate(metrics)
        # 策略选择最终动作
        selected = self.policy.select(candidates, metrics)
        # 执行动作并返回执行结果
        results = [self.executor.execute(a) for a in selected]
        return results
