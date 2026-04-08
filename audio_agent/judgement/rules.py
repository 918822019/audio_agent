# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/judgement/rules.py
from typing import Callable, Any, Dict, List, Optional
from .context import RuleResult


# 类 `Rule`：自动注释模板，需补充详细说明（Google 风格）。
class Rule:
    """简单规则对象：用于把“指标条件”映射为“动作建议”。

    这个类是决策链路最基础的单元，可以把它理解成：
    - 输入：一份 metrics 指标字典
    - 输出：是否命中（True/False）以及命中后对应的动作 action

    为什么单独封装成类而不是只用函数？
    --------------------------------
    1) 可读性更强：每条规则都有独立 name，方便日志和审计追踪；
    2) 可扩展：后续可在 Rule 内增加 enabled、version、owner 等元信息；
    3) 统一接口：RuleSet 能够按同一方式管理/执行规则集合。
    """

    def __init__(
        self,
        name: str,
        predicate: Callable[[Dict[str, Any]], bool],
        action: Dict[str, Any],
    ):
        """
        初始化一条规则。

        参数:
          name:
            规则名，建议语义清晰（例如 "high_rms_reduce_gain"）。
          predicate:
            判定函数，签名为 predicate(metrics)->bool。
            返回 True 表示规则命中。
          action:
            命中后动作模板（dict），常见字段：
            - name: 动作名
            - params: 参数字典
            - priority: 优先级（数值越大越优先）
            - cooldown: 冷却时间（可选）
            - meta: 扩展元数据（可选）
        """
        self.name = name
        self.predicate = predicate
        self.action = action

    def evaluate(self, metrics: Dict[str, Any]) -> bool:
        """执行规则判定，返回是否命中。

        设计细节：
        - 内部吞掉 predicate 异常并返回 False；
        - 这样可避免单条规则 bug 影响整条决策链路稳定性。

        参数:
          metrics: 当前输入指标字典。

        返回:
          bool: True=命中，False=未命中或判定异常。
        """
        try:
            return bool(self.predicate(metrics))
        except Exception:
            return False

    def evaluate_with_result(self, metrics: Dict[str, Any]) -> Optional[RuleResult]:
        """执行判定并在命中时返回结构化 RuleResult。

        相比 evaluate()，这个方法更“策略友好”：
        - 会把 action 统一封装为 RuleResult；
        - 便于 Policy 层读取 priority/cooldown/meta 等字段；
        - 避免在策略层反复做字段容错。

        参数:
          metrics: 当前输入指标字典。

        返回:
          RuleResult | None:
            - 命中时返回 RuleResult
            - 未命中或异常时返回 None
        """
        try:
            ok = bool(self.predicate(metrics))
        except Exception:
            ok = False
        if not ok:
            return None

        # action 兼容保护：
        # 若外部误传非 dict，这里退化成仅有 name 的动作结构，避免崩溃。
        action = (
            dict(self.action)
            if isinstance(self.action, dict)
            else {"name": str(self.action)}
        )

        # priority 缺省为 0
        priority = int(action.get("priority", 0))

        # cooldown 可为 None（由策略层决定是否使用默认值）
        cooldown = action.get("cooldown")

        # meta 必须是 dict，非法类型回退为空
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


# 类 `RuleSet`：自动注释模板，需补充详细说明（Google 风格）。
class RuleSet:
    """规则集合容器：负责管理多条 Rule 并执行批量评估。

    角色定位：
    - Rule：单条规则逻辑
    - RuleSet：规则编排与批量评估入口

    这层不做“最终决策”，只产出“候选动作”，最终由 Policy 进行筛选。
    """

    def __init__(self, rules: List[Rule] = None):
        """
        初始化规则集合。

        参数:
          rules:
            可选初始规则列表。若为 None 则创建空集合。
        """
        self.rules = list(rules or [])

    def add(self, rule: Rule):
        """向集合追加一条规则。"""
        self.rules.append(rule)

    def evaluate(self, metrics: Dict[str, Any]) -> List[Dict[str, Any]]:
        """兼容旧接口：返回命中动作的 dict 列表。

        返回结构示例：
          [
            {"rule": "high_rms", "name": "reduce_gain", "params": {...}, "priority": 10},
            ...
          ]

        说明：
        - 该接口保留给历史调用方；
        - 新代码优先使用 evaluate_results() 获取结构化结果。
        """
        actions = []
        for r in self.rules:
            if r.evaluate(metrics):
                # 在动作中附带 rule 名，增强可解释性
                actions.append({"rule": r.name, **r.action})
        return actions

    def evaluate_results(self, metrics: Dict[str, Any]) -> List[RuleResult]:
        """返回结构化 RuleResult 列表（推荐新接口）。

        优点：
        - 字段稳定（rule/action/priority/cooldown/meta）；
        - Policy 层可直接消费，减少类型判断与容错分支；
        - 更利于后续做审计与可观测性统一。

        参数:
          metrics: 当前输入指标字典。

        返回:
          List[RuleResult]: 所有命中规则的结构化结果（按规则注册顺序）。
        """
        results: List[RuleResult] = []
        for r in self.rules:
            res = r.evaluate_with_result(metrics)
            if res is not None:
                results.append(res)
        return results
