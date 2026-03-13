from typing import Dict, Any, List, Optional
from .rules import RuleSet
from .policies import BasePolicy, SimplePolicy
from .actions import ActionExecutor
from .context import DecisionContext, RuleResult
from audio_agent.hardware.abstraction import AudioHardwareInterface
import numpy as np


class DecisionEngine:
    """决策引擎：接收监测指标并根据规则与策略输出动作。"""

    def __init__(
        self,
        rules: RuleSet = None,
        policy: BasePolicy = None,
        executor: ActionExecutor = None,
        hw_info: Optional[Dict[str, Any]] = None,
        hw_interface: Optional[AudioHardwareInterface] = None,
        capabilities: Optional[Dict[str, Any]] = None,
    ):
        self.rules = rules or RuleSet()
        self.policy = policy or SimplePolicy()
        self.executor = executor or ActionExecutor()
        self.capabilities = capabilities or {}
        # 如果传入了硬件接口，优先使用其探测结果；否则使用传入的 hw_info 或空字典
        self.hw_interface = hw_interface
        if hw_interface is not None:
            try:
                self.hw_info = hw_interface.probe_hardware() or {}
            except Exception:
                # 探测失败时回退到外部传入的 hw_info 或空字典
                self.hw_info = hw_info or {}
        else:
            self.hw_info = hw_info or {}

        if self.capabilities:
            if not isinstance(self.hw_info, dict):
                self.hw_info = {}
            self.hw_info.setdefault("mcp_capabilities", self.capabilities)

    def process(
        self, metrics: Dict[str, Any], context: Optional[DecisionContext] = None
    ) -> List[Any]:
        """Process incoming metrics and return list of executed Action results.

        If provided, `context` is used; otherwise a default DecisionContext is created
        and populated with cached hardware info (if available).
        """
        if context is None:
            context = DecisionContext(metrics=metrics, hw_info=self.hw_info)

        # 评估规则集，优先使用结构化结果接口
        try:
            candidates: List[RuleResult] = self.rules.evaluate_results(metrics)
        except Exception:
            # 回退到旧的 dict 风格
            raw = self.rules.evaluate(metrics)
            candidates = raw  # type: ignore

        # 策略选择最终动作（策略现在接收 DecisionContext）
        selected = self.policy.select(candidates, context)

        # 执行动作并返回执行结果
        results = [
            self.executor.execute(a.action if isinstance(a, RuleResult) else a)
            for a in selected
        ]
        # 记录到上下文历史
        for r in results:
            context.add_history({"action": getattr(r, "name", str(r)), "time": r})
        return results

    def tune_audio(self, audio_data: np.ndarray, samplerate: int) -> np.ndarray:
        """实例方法：对输入音频做基础调优。"""
        return tune_audio(audio_data, samplerate)


def tune_audio(audio_data: np.ndarray, samplerate: int) -> np.ndarray:
    """模块级函数：供 API 直接导入调用。"""
    _ = samplerate
    gain = 10 ** (3.0 / 20.0)
    out = np.asarray(audio_data, dtype=np.float64) * gain
    peak = np.max(np.abs(out))
    if peak > 0:
        out = out / peak * 0.98
    return out
