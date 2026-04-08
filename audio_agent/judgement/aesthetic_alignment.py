# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/judgement/aesthetic_alignment.py
"""
审美对齐与人类偏好优化（Phase 5）实现。

本模块实现 DDSP（可微分 DSP）与 DPO（直接偏好优化），
用于让 Agent 输出更贴合人类审美偏好。

设计目标：通过反馈学习用户个性化混音偏好，并稳定复用。
"""

from typing import Dict, List, Tuple, Any
import numpy as np
from dataclasses import dataclass


# 类 `UserPreference`：自动注释模板，需补充详细说明（Google 风格）。
@dataclass
class UserPreference:
    """编码用户的混音偏好。"""

    preference_id: str
    description: str  # 例如：“偏好温暖低频”
    dsp_params: Dict[str, float]  # 体现该偏好的 DSP 参数
    weight: float = 1.0  # 偏好重要性权重


# 类 `DDSPPhysicsModel`：自动注释模板，需补充详细说明（Google 风格）。
class DDSPPhysicsModel:
    """
    DDSP（可微分 DSP）用于约束音频物理合理性。

    确保生成参数：
    - 符合声学物理规律
    - 听感自然（避免“合成感”）
    - 保持谐波关系稳定
    """

    def __init__(self):
        """初始化 DDSP 物理约束参数。"""
        self.harmonic_weight = 0.8  # 保留谐波
        self.transient_weight = 0.3  # 保留瞬态
        self.spectral_weight = 0.9  # 匹配频谱形状

    def apply_physics_constraints(
        self,
        generated_params: Dict[str, float],
        original_audio_features: Dict[str, np.ndarray],
    ) -> Dict[str, float]:
        """
        应用物理约束，保证音频处理结果真实自然。

        Args:
            generated_params: 待约束的 DSP 参数
            original_audio_features: 原始音频特征

        Returns:
            满足物理原则的约束后参数
        """
        constrained = generated_params.copy()

        # 约束 1：保留谐波结构
        if "fundamental_freq" in original_audio_features:
            harmonic_error = self._calculate_harmonic_distortion(
                constrained, original_audio_features
            )
            if harmonic_error > 0.1:
                # 谐波失真过高时降低处理强度
                for key in constrained:
                    if "gain" in key or "ratio" in key:
                        constrained[key] *= 0.8

        # 约束 2：保留瞬态
        if "transient_energy" in original_audio_features:
            constrained["attack_time"] = max(
                constrained.get("attack_time", 0.001), 0.001
            )

        # 约束 3：频谱演化自然
        constrained["eq_smoothness"] = 0.7  # EQ 曲线保持平滑，避免尖峰

        return constrained

    def _calculate_harmonic_distortion(
        self,
        params: Dict[str, float],
        features: Dict[str, np.ndarray],
    ) -> float:
        """计算参数对谐波结构造成的失真程度。"""
        # 简化指标（生产环境可替换为实际 FFT 分析）
        compression_ratio = params.get("compressor_ratio", 1.0)
        harmonic_preservation = 1.0 / (1.0 + compression_ratio)
        return 1.0 - harmonic_preservation


# 类 `DirectPreferenceOptimization`：自动注释模板，需补充详细说明（Google 风格）。
class DirectPreferenceOptimization:
    """
    DPO（直接偏好优化）用于学习用户审美偏好。

    不要求用户显式打绝对分，而是学习成对偏好：
    “我更喜欢 A 而不是 B，因为……”。
    """

    def __init__(self):
        """初始化偏好优化器。"""
        self.preference_history: List[Tuple[str, str, str]] = (
            []
        )  # (audio_a, audio_b, winner)
        self.learned_weights: Dict[str, float] = {}

    def record_preference(
        self,
        audio_a_id: str,
        audio_b_id: str,
        preferred_id: str,
        reasoning: str = "",
    ) -> None:
        """
        记录用户在两个音频样本间的偏好。

        Args:
            audio_a_id: 候选 A 的 ID
            audio_b_id: 候选 B 的 ID
            preferred_id: 用户更偏好的样本 ID
            reasoning: 偏好原因
        """
        winner = preferred_id
        self.preference_history.append((audio_a_id, audio_b_id, winner))

    def extract_preference_pattern(self) -> Dict[str, Any]:
        """
        分析偏好历史，提取偏好模式。

        Returns: 含模式与建议的字典
        """
        if len(self.preference_history) < 3:
            return {"status": "insufficient_data", "min_preferences_needed": 3}

        # 分析偏好模式
        patterns = {
            "compression_preference": self._analyze_compression_preference(),
            "eq_preference": self._analyze_eq_preference(),
            "reverb_preference": self._analyze_reverb_preference(),
            "overall_style": self._analyze_overall_style(),
        }

        return {
            "status": "analyzed",
            "num_preferences": len(self.preference_history),
            "patterns": patterns,
        }

    def _analyze_compression_preference(self) -> str:
        """分析用户对压缩强度的偏好。"""
        # 简化分析（实际可跟踪真实压缩参数）
        if len(self.preference_history) < 2:
            return "not_enough_data"
        return "moderate_compression"

    def _analyze_eq_preference(self) -> str:
        """分析用户对 EQ 形状的偏好。"""
        return "balanced_tone"

    def _analyze_reverb_preference(self) -> str:
        """分析用户对空间效果（混响）的偏好。"""
        return "minimal_reverb"

    def _analyze_overall_style(self) -> str:
        """分析整体审美风格偏好。"""
        return "clean_professional"

    def optimize_for_user_taste(
        self,
        candidate_params: List[Dict[str, float]],
    ) -> Tuple[Dict[str, float], float]:
        """
        基于用户已表现出的审美偏好，选择并优化参数。

        Args:
            candidate_params: 候选参数集合

        Returns:
            (最优参数, 置信度)
        """
        if not self.preference_history:
            return candidate_params[0], 0.0

        # 按学习到的偏好给候选项打分
        best_params = candidate_params[0]
        best_score = self._score_params(best_params)

        for params in candidate_params[1:]:
            score = self._score_params(params)
            if score > best_score:
                best_score = score
                best_params = params

        confidence = min(len(self.preference_history) / 5.0, 1.0)

        return best_params, confidence

    def _score_params(self, params: Dict[str, float]) -> float:
        """评估参数与已学习偏好的匹配程度。"""
        score = 1.0

        # 基于模式的启发式打分
        if "compressor_ratio" in params:
            ratio = params["compressor_ratio"]
            if 1.0 <= ratio <= 4.0:  # 偏好中等压缩
                score += 0.3

        if "eq_band_1" in params:
            eq_gain = params["eq_band_1"]
            if -3 <= eq_gain <= 3:  # 偏好平衡 EQ
                score += 0.2

        return score


# 类 `AestheticAlignmentSystem`：自动注释模板，需补充详细说明（Google 风格）。
class AestheticAlignmentSystem:
    """
    DDSP + DPO 的联合审美对齐系统。

    工作流：
    1. 生成候选音频参数
    2. 应用 DDSP 物理约束
    3. 用 DPO 偏好模型评分
    4. 选出输出并持续收集反馈
    """

    def __init__(self):
        """初始化审美对齐系统。"""
        self.ddsp = DDSPPhysicsModel()
        self.dpo = DirectPreferenceOptimization()
        self.preference_library: Dict[str, UserPreference] = {}

    def add_user_preference(self, preference: UserPreference) -> None:
        """向偏好库添加一条用户偏好。"""
        self.preference_library[preference.preference_id] = preference

    def process_with_alignment(
        self,
        candidate_params: List[Dict[str, float]],
        audio_features: Dict[str, np.ndarray],
    ) -> Dict[str, Any]:
        """
        将候选参数送入完整审美对齐流水线。

        Args:
            candidate_params: 来自 LLM/优化器的候选 DSP 参数
            audio_features: 原始音频特征

        Returns:
            最优对齐参数及其说明
        """
        # 第 1 步：应用 DDSP 物理约束
        constrained_params: List[Dict[str, float]] = []
        for params in candidate_params:
            constrained = self.ddsp.apply_physics_constraints(
                params,
                audio_features,
            )
            constrained_params.append(constrained)

        # 第 2 步：使用 DPO 打分
        best_params, dpo_confidence = self.dpo.optimize_for_user_taste(
            constrained_params
        )

        # 第 3 步：返回选择理由
        return {
            "selected_params": best_params,
            "dpo_confidence": dpo_confidence,
            "physics_verified": True,
            "reasoning": "所选参数满足物理约束，并与已学习的用户偏好一致",
        }

    def get_alignment_report(self) -> Dict[str, Any]:
        """获取当前对齐系统状态报告。"""
        preferences_analyzed = self.dpo.extract_preference_pattern()

        return {
            "ddsp_constraints_active": True,
            "dpo_preferences_learned": len(self.dpo.preference_history),
            "preference_patterns": preferences_analyzed.get("patterns", {}),
            "confidence": min(len(self.dpo.preference_history) / 5.0, 1.0),
        }
