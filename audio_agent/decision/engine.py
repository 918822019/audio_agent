from typing import Dict, Any, List, Optional
from .rules import RuleSet
from .policies import BasePolicy, SimplePolicy
from .actions import ActionExecutor
from .context import DecisionContext, RuleResult
from audio_agent.hardware.abstraction import AudioHardwareInterface
import numpy as np
import time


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
        self.hw_interface = hw_interface
        if hw_interface is not None:
            try:
                self.hw_info = hw_interface.probe_hardware() or {}
            except Exception:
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
        if context is None:
            context = DecisionContext(metrics=metrics, hw_info=self.hw_info)

        try:
            candidates: List[RuleResult] = self.rules.evaluate_results(metrics)
        except Exception:
            raw = self.rules.evaluate(metrics)
            candidates = raw  # type: ignore

        selected = self.policy.select(candidates, context)

        exec_options = {}
        if isinstance(context.config, dict):
            exec_options = context.config.get("exec_options", {}) or {}

        request_id = str(exec_options.get("request_id") or "")
        trace_id = str(exec_options.get("trace_id") or request_id)

        results = []
        for a in selected:
            payload = a.action if isinstance(a, RuleResult) else a
            started = time.perf_counter()
            ts_now = time.time()
            try:
                res = self.executor.execute(payload, options=exec_options)
                latency_ms = (time.perf_counter() - started) * 1000.0
                context.add_history(
                    {
                        "timestamp": ts_now,
                        "time": ts_now,  # backward-compatible
                        "request_id": request_id,
                        "trace_id": trace_id,
                        "status": "succeeded",
                        "latency_ms": round(float(latency_ms), 2),
                        "action": {
                            "name": getattr(res, "name", None),
                            "params": getattr(res, "params", None),
                        },
                    }
                )
                results.append(res)
            except Exception:
                latency_ms = (time.perf_counter() - started) * 1000.0
                context.add_history(
                    {
                        "timestamp": ts_now,
                        "time": ts_now,  # backward-compatible
                        "request_id": request_id,
                        "trace_id": trace_id,
                        "status": "failed",
                        "latency_ms": round(float(latency_ms), 2),
                        "action": payload if isinstance(payload, dict) else {"name": str(payload)},
                    }
                )
                raise

        return results

    def tune_audio(self, audio_data: np.ndarray, samplerate: int) -> np.ndarray:
        return tune_audio(audio_data, samplerate)


def tune_audio(audio_data: np.ndarray, samplerate: int) -> np.ndarray:
    _ = samplerate
    gain = 10 ** (3.0 / 20.0)
    out = np.asarray(audio_data, dtype=np.float64) * gain
    peak = np.max(np.abs(out))
    if peak > 0:
        out = out / peak * 0.98
    return out
