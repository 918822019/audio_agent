# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/judgement/multi_agent_mixer.py
"""
多智能体协同系统 - 第三阶段实现

本模块实现基于 LangGraph 的多智能体音频混音编排。
通过结构化状态流转，使 Mixer Agent、Mastering Agent 和 Critic Agent
协同完成最优音频处理。

完整设计说明：docs/planning/INTEGRATION_STRATEGY.md 第三阶段章节
"""

from typing import Dict, List, Any, Optional
from dataclasses import dataclass
from enum import Enum


# 类 `AgentRole`：自动注释模板，需补充详细说明（Google 风格）。
class AgentRole(Enum):
    """多智能体混音系统中的角色定义。"""

    MIXER = "mixer"  # 负责各轨道的平衡与动态
    MASTERING = "mastering"  # 负责整体响度与最终处理
    CRITIC = "critic"  # 负责质量评估与是否通过


# 类 `MixingState`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class MixingState:
    """多智能体混音工作流的状态表示。"""

    iteration: int
    current_dsp_params: Dict[str, Any]
    metrics: Dict[str, float]  # LUFS、THD、余量等指标
    history: List[Dict[str, Any]]
    approved: bool = False
    feedback: str = ""


# 类 `MultiAgentMixer`：自动注释模板，需补充详细说明（Google 风格）。
class MultiAgentMixer:
    """
    协调多个专用智能体完成音频混音。

    工作流：
    1. MIXER Agent：调整分轨参数（压缩、EQ）
    2. MASTERING Agent：调整整体响度与总线链路
    3. CRITIC Agent：评估质量并决定通过或打回
    4. 循环迭代直到满足目标
    """

    def __init__(self, max_iterations: int = 10):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            max_iterations (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.max_iterations = max_iterations
        self.state: Optional[MixingState] = None

    def initialize_state(
        self,
        initial_dsp_params: Dict[str, Any],
        initial_metrics: Dict[str, float],
    ) -> MixingState:
        """初始化混音工作流状态。"""
        self.state = MixingState(
            iteration=0,
            current_dsp_params=initial_dsp_params.copy(),
            metrics=initial_metrics.copy(),
            history=[],
            approved=False,
            feedback="",
        )
        return self.state

    def mixer_agent_step(
        self,
        current_state: MixingState,
        user_feedback: str,
    ) -> Dict[str, Any]:
        """
        Mixer Agent：调整分轨动态与音色塑形。

        职责：
        - 分析用户反馈
        - 调整压缩比与阈值
        - 调整 EQ 以塑造音色
        - 返回建议参数改动

        参数：
            current_state: 当前混音状态
            user_feedback: 用户对目标变化的描述

        返回：
            建议的 DSP 参数改动
        """
        proposed_changes = {
            "agent": AgentRole.MIXER.value,
            "reasoning": f"Analyzer feedback: {user_feedback}",
            "proposed_params": current_state.current_dsp_params.copy(),
        }

        # 基于常见关键词的简化规则调参
        feedback_lower = user_feedback.lower()

        if "compress" in feedback_lower or "squeeze" in feedback_lower:
            if "proposed_params" in proposed_changes:
                proposed_changes["proposed_params"]["compressor_ratio"] = 4.0

        if "eq" in feedback_lower or "tone" in feedback_lower:
            if "proposed_params" in proposed_changes:
                proposed_changes["proposed_params"]["eq_band_1"] = 3.0

        if "limit" in feedback_lower or "protect" in feedback_lower:
            if "proposed_params" in proposed_changes:
                proposed_changes["proposed_params"]["limiter_threshold_db"] = -1.0

        return proposed_changes

    def mastering_agent_step(
        self,
        current_state: MixingState,
        mixer_proposals: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Mastering Agent：调整响度与最终处理链。

        职责：
        - 保证目标 LUFS
        - 防止削波
        - 进行最终润色（压缩、EQ）
        - 返回整合后的参数

        参数：
            current_state: 当前混音状态
            mixer_proposals: 来自 Mixer Agent 的建议

        返回：
            带响度优化的最终 DSP 参数
        """
        integrated_params = mixer_proposals.get("proposed_params", {})

        # 母带层处理
        current_lufs = current_state.metrics.get("lufs", -23.0)
        target_lufs = -14.0  # 常见母带响度目标

        integrated_params["final_gain_db"] = target_lufs - current_lufs
        integrated_params["master_limiter_threshold_db"] = -0.1

        return {
            "agent": AgentRole.MASTERING.value,
            "reasoning": f"Target LUFS: {target_lufs}, Current: {current_lufs}",
            "integrated_params": integrated_params,
        }

    def critic_agent_step(
        self,
        current_state: MixingState,
        mastering_params: Dict[str, Any],
        audio_metrics: Dict[str, float],
    ) -> Dict[str, Any]:
        """
        Critic Agent：评估质量并决定通过或打回。

        职责：
        - 检查音频指标（THD、余量等）
        - 对比处理前后质量
        - 给出通过（approved=True）或修改建议

        参数：
            current_state: 当前混音状态
            mastering_params: Mastering Agent 的参数结果
            audio_metrics: 处理后音频指标

        返回：
            审批结论与反馈
        """
        integrated = mastering_params.get("integrated_params", {})

        # 质量检查
        thd = audio_metrics.get("thd", 0.0)
        headroom = audio_metrics.get("headroom_db", -3.0)
        clipping = audio_metrics.get("clipping", False)

        approved = True
        feedback = ""

        if clipping:
            approved = False
            feedback = "REJECT: Clipping detected. Need lower gain."
        elif thd > 0.005:
            approved = False
            feedback = f"REJECT: THD too high ({thd:.4f}). Need less compression."
        elif headroom > -1.0:
            approved = False
            feedback = (
                f"REJECT: Insufficient headroom ({headroom:.2f}dB). Need more limiting."
            )
        else:
            feedback = "APPROVE: Audio quality meets standards."

        return {
            "agent": AgentRole.CRITIC.value,
            "approved": approved,
            "feedback": feedback,
            "metrics_checked": audio_metrics,
        }

    def run_mixing_cycle(
        self,
        initial_state: MixingState,
        user_feedback: str,
        simulated_audio_metrics: Dict[str, float],
    ) -> Dict[str, Any]:
        """
        执行一轮完整的三智能体混音循环。

        参数：
            initial_state: 初始混音状态
            user_feedback: 用户期望的调整方向
            simulated_audio_metrics: 音频处理得到的指标

        返回：
            含全部智能体输出的完整循环结果
        """
        self.state = initial_state
        self.state.iteration += 1

        # 依次运行三个智能体
        mixer_output = self.mixer_agent_step(self.state, user_feedback)
        mastering_output = self.mastering_agent_step(self.state, mixer_output)
        critic_output = self.critic_agent_step(
            self.state, mastering_output, simulated_audio_metrics
        )

        # 根据结果更新状态
        self.state.current_dsp_params = mastering_output.get("integrated_params", {})
        self.state.approved = critic_output.get("approved", False)
        self.state.feedback = critic_output.get("feedback", "")
        self.state.metrics.update(simulated_audio_metrics)

        # 写入历史记录
        self.state.history.append(
            {
                "iteration": self.state.iteration,
                "mixer": mixer_output,
                "mastering": mastering_output,
                "critic": critic_output,
            }
        )

        return {
            "iteration": self.state.iteration,
            "approved": self.state.approved,
            "feedback": self.state.feedback,
            "final_params": self.state.current_dsp_params,
            "all_outputs": {
                "mixer": mixer_output,
                "mastering": mastering_output,
                "critic": critic_output,
            },
        }

    def get_workflow_summary(self) -> Dict[str, Any]:
        """获取多智能体工作流摘要。"""
        if not self.state:
            return {"status": "uninitialized"}

        return {
            "iterations_completed": self.state.iteration,
            "approved": self.state.approved,
            "final_feedback": self.state.feedback,
            "num_history_entries": len(self.state.history),
            "final_dsp_params": self.state.current_dsp_params,
        }
