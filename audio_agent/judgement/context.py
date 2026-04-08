# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/judgement/context.py
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional
import time


# 类 `RuleResult`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class RuleResult:
    """
    规则命中后的结构化结果（Rule -> Action 的标准载体）。

    为什么需要这个数据结构？
    ---------------------------
    在早期版本中，规则通常直接返回 dict（如 {"name":"set_gain","priority":10}）。
    这种做法虽然简单，但随着策略复杂化会出现问题：

    1) 语义不稳定：不同规则返回字段不统一；
    2) 扩展困难：cooldown、meta、rule_name 等信息容易丢失；
    3) 策略层处理分支多：需要反复判断“是 dict 还是对象”。

    因此引入 RuleResult，把规则命中信息标准化为固定字段，方便策略层统一处理。

    字段说明：
    ----------
    - rule:
        触发该动作的规则名（用于可解释性与审计追踪）。
    - action:
        动作字典，通常包含 name/params/priority/cooldown 等。
    - priority:
        优先级（整数，越大越优先）。
    - cooldown:
        冷却时间（秒）。在 ContextAwarePolicy 中用于抑制重复触发。
    - meta:
        扩展元数据，给策略/日志/调试使用（不参与核心执行协议）。
    """

    rule: str
    action: Dict[str, Any]
    priority: int = 0
    cooldown: Optional[float] = None
    meta: Dict[str, Any] = field(default_factory=dict)


# 类 `DecisionContext`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class DecisionContext:
    """
    决策上下文对象：在“规则评估 -> 策略筛选 -> 执行记录”过程中传递共享状态。

    设计目标：
    ----------
    1) 把一次决策调用的“输入、环境、历史、配置”收敛到一个对象；
    2) 避免函数参数无限增长（metrics/hw_info/history/config 分散传递）；
    3) 让策略层（尤其 ContextAwarePolicy）可读取历史与能力信息做更智能判断。

    字段说明：
    ----------
    - metrics:
        当前轮输入指标（例如 rms_db、peak_db、latency 等）。
    - timestamp:
        当前决策时刻（秒级时间戳），默认 time.time()。
        策略可用它做 cooldown 判定。
    - history:
        历史执行记录列表。由 DecisionEngine.process() 写入。
        典型项包含：
          {
            "timestamp": ...,
            "request_id": ...,
            "trace_id": ...,
            "status": "succeeded|failed",
            "latency_ms": ...,
            "action": {...}
          }
    - hw_info:
        硬件信息快照（可包含 mcp_capabilities），供策略做 capability 过滤。
    - config:
        运行时配置（例如 exec_options），用于把 request_id/timeout 等透传给执行器。

    使用建议：
    ----------
    - API 层如有 request_id/trace_id，建议放入 config.exec_options；
    - 若做长期上下文策略，可在调用方维护并复用 history 列表。
    """

    metrics: Dict[str, Any]
    timestamp: float = field(default_factory=lambda: time.time())
    history: List[Dict[str, Any]] = field(default_factory=list)
    hw_info: Dict[str, Any] = field(default_factory=dict)
    config: Dict[str, Any] = field(default_factory=dict)

    def add_history(self, entry: Dict[str, Any]):
        """
        向上下文历史追加一条记录。

        说明：
        - 当前实现是 append（保持时间顺序：旧 -> 新）；
        - 不在此处做字段校验，约束由调用方（通常 DecisionEngine）保证；
        - 策略层读取 history 时建议做字段容错（已有实现遵循该原则）。

        参数:
          entry: 单条历史记录字典。
        """
        self.history.append(entry)
