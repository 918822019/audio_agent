from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import time


@dataclass
class RuleResult:
    """结构化规则触发结果。

    Attributes:
        rule: 规则名称
        action: 动作字典（包含 name/params/priority 等）
        priority: 优先级（从 action 中提取，缺省 0）
        cooldown: 冷却时间（秒），如果存在于 action 中
        meta: 任意元数据
    """

    rule: str
    action: Dict[str, Any]
    priority: int = 0
    cooldown: Optional[float] = None
    meta: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DecisionContext:
    """决策上下文：传递给策略与规则以便做出基于历史/硬件的决策。"""

    metrics: Dict[str, Any]
    timestamp: float = field(default_factory=lambda: time.time())
    history: List[Dict[str, Any]] = field(default_factory=list)
    hw_info: Dict[str, Any] = field(default_factory=dict)
    config: Dict[str, Any] = field(default_factory=dict)

    def add_history(self, entry: Dict[str, Any]):
        self.history.append(entry)
