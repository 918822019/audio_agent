# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/judgement/engine.py
from typing import Dict, Any, List, Optional
from .rules import RuleSet
from .policies import BasePolicy, SimplePolicy
from .actions import ActionExecutor
from .context import DecisionContext, RuleResult
from audio_agent.hardware.abstraction import AudioHardwareInterface
import numpy as np
import time


# 类 `DecisionEngine`：自动注释模板，需补充详细说明（Google 风格）。
class DecisionEngine:
    """
    决策引擎：把“分析指标 metrics”转换成“执行动作 actions”。

    核心链路：
      1) RuleSet 评估：根据规则筛出候选动作；
      2) Policy 选择：对候选动作做排序/过滤/限流；
      3) ActionExecutor 执行：带幂等/重试/熔断/审计治理能力；
      4) 写入 DecisionContext.history：形成可追踪执行历史。

    该类是 decision 子系统的编排核心，不直接关心硬件细节和算法细节。
    """

    def __init__(
        self,
        rules: RuleSet = None,
        policy: BasePolicy = None,
        executor: ActionExecutor = None,
        hw_info: Optional[Dict[str, Any]] = None,
        hw_interface: Optional[AudioHardwareInterface] = None,
        capabilities: Optional[Dict[str, Any]] = None,
    ):
        """
        初始化决策引擎。

        参数:
          rules:
            规则集，缺省创建空 RuleSet。
          policy:
            策略对象，缺省 SimplePolicy。
          executor:
            执行器，缺省 ActionExecutor。
          hw_info:
            可选硬件信息快照（当未提供 hw_interface 时使用）。
          hw_interface:
            可选硬件抽象实例。若提供，会尝试调用 probe_hardware 填充 hw_info。
          capabilities:
            可选能力字典（例如 MCP capabilities），会注入到 hw_info。

        设计说明：
          - 支持“纯软件模式”（无硬件）和“硬件探测模式”两种初始化路径；
          - capabilities 注入后，策略层可做 capability-aware 过滤。
        """
        self.rules = rules or RuleSet()
        self.policy = policy or SimplePolicy()
        self.executor = executor or ActionExecutor()
        self.capabilities = capabilities or {}
        self.hw_interface = hw_interface

        # 优先通过 hw_interface 获取实时探测结果，否则使用外部传入 hw_info
        if hw_interface is not None:
            try:
                self.hw_info = hw_interface.probe_hardware() or {}
            except Exception:
                self.hw_info = hw_info or {}
        else:
            self.hw_info = hw_info or {}

        # 注入能力字典，统一放在 hw_info["mcp_capabilities"] 下，供策略层读取
        if self.capabilities:
            if not isinstance(self.hw_info, dict):
                self.hw_info = {}
            self.hw_info.setdefault("mcp_capabilities", self.capabilities)

    def process(
        self, metrics: Dict[str, Any], context: Optional[DecisionContext] = None
    ) -> List[Any]:
        """
        执行完整决策流程并返回执行结果列表。

        参数:
          metrics:
            当前输入指标（例如 rms_db/peak_db/latency 等）。
          context:
            决策上下文。若未传则自动创建（包含 metrics + hw_info）。

        返回:
          执行结果对象列表（通常是 ActionExecutor 返回的 Action 实例）。

        过程细节：
          A) 规则评估：
             - 优先调用 evaluate_results（结构化 RuleResult）；
             - 失败则回退 evaluate（兼容旧接口，返回 dict 列表）。
          B) 策略筛选：
             - 调用 policy.select(candidates, context)。
          C) 执行并记录 history：
             - 每个动作执行时记录 timestamp/request_id/trace_id/status/latency_ms/action；
             - 成功写 status=succeeded；
             - 失败写 status=failed 并继续抛出异常给上层处理。

        说明：
          - request_id/trace_id 从 context.config.exec_options 读取；
          - 若调用方未提供 exec_options，则记录为空字符串。
        """
        if context is None:
            context = DecisionContext(metrics=metrics, hw_info=self.hw_info)

        # =========================
        # A) 规则评估
        # =========================
        try:
            candidates: List[RuleResult] = self.rules.evaluate_results(metrics)
        except Exception:
            # 兼容旧规则接口：返回 dict action 列表
            raw = self.rules.evaluate(metrics)
            candidates = raw  # type: ignore

        # =========================
        # B) 策略筛选
        # =========================
        selected = self.policy.select(candidates, context)

        # 从上下文中提取执行器选项
        exec_options = {}
        if isinstance(context.config, dict):
            exec_options = context.config.get("exec_options", {}) or {}

        request_id = str(exec_options.get("request_id") or "")
        trace_id = str(exec_options.get("trace_id") or request_id)

        # =========================
        # C) 执行 + 历史记录
        # =========================
        results = []
        for a in selected:
            # 兼容 RuleResult 与 dict 两种候选格式
            payload = a.action if isinstance(a, RuleResult) else a

            started = time.perf_counter()
            ts_now = time.time()
            try:
                res = self.executor.execute(payload, options=exec_options)
                latency_ms = (time.perf_counter() - started) * 1000.0

                # 结构化 history（成功）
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

                # 结构化 history（失败）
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
                # 保持失败可见性：继续向上抛
                raise

        return results

    def tune_audio(self, audio_data: np.ndarray, samplerate: int) -> np.ndarray:
        """
        决策引擎上的音频调优快捷入口。

        当前实现直接委托模块级 tune_audio 函数，便于后续替换为更复杂策略。
        """
        return tune_audio(audio_data, samplerate)


# 函数 `tune_audio`：自动注释模板，需补充详细说明（Google 风格）。
def tune_audio(audio_data: np.ndarray, samplerate: int) -> np.ndarray:
    """
    简易音频调优函数（默认兜底实现）。

    当前策略非常保守：
      1) 固定 +3 dB 增益；
      2) 根据峰值做归一化保护，最终峰值限制在 0.98。

    参数:
      audio_data:
        输入音频数组。
      samplerate:
        采样率（当前版本未使用，保留参数位以兼容接口）。

    返回:
      调整后的 float64 音频数组。
    """
    _ = samplerate
    gain = 10 ** (3.0 / 20.0)
    out = np.asarray(audio_data, dtype=np.float64) * gain
    peak = np.max(np.abs(out))
    if peak > 0:
        out = out / peak * 0.98
    return out
