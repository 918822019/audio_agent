# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/constraints/validator.py
from __future__ import annotations

from typing import Any

import numpy as np

from .checks import build_validation_result
from .checks import check_output_safety
from .checks import estimate_thd
from .constants import CLIPPING_MARGIN_DB
from .constants import LATENCY_MAX_MS
from .constants import OUTPUT_HEADROOM_DB
from .constants import THD_MAX


# 类 `AudioConstraintValidator`：自动注释模板，需补充详细说明（Google 风格）。
class AudioConstraintValidator:
    """对音频执行硬性安全约束校验。"""

    OUTPUT_HEADROOM_DB = OUTPUT_HEADROOM_DB
    THD_MAX = THD_MAX
    LATENCY_MAX_MS = LATENCY_MAX_MS
    CLIPPING_MARGIN_DB = CLIPPING_MARGIN_DB

    def __init__(self):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self.violations: list[str] = []

    def check_output_safety(
        self,
        audio: np.ndarray,
    ) -> tuple[bool, list[str]]:
        """执行 `check_output_safety` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            audio (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return check_output_safety(
            audio,
            output_headroom_db=self.OUTPUT_HEADROOM_DB,
        )

    def estimate_thd(self, audio: np.ndarray) -> float:
        """执行 `estimate_thd` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            audio (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        return estimate_thd(audio)

    def validate_all_constraints(
        self,
        audio_input: np.ndarray,
        audio_output: np.ndarray,
        latency_ms: float = 0,
    ) -> dict[str, Any]:
        """执行 `validate_all_constraints` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            audio_input (Any): 参数说明。
            audio_output (Any): 参数说明。
            latency_ms (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        _ = audio_input
        _, output_issues = self.check_output_safety(audio_output)
        critical_issues = [
            issue for issue in output_issues if issue.startswith("CRITICAL")
        ]
        warnings = [issue for issue in output_issues if issue.startswith("WARNING")]

        thd = self.estimate_thd(audio_output)
        if thd > self.THD_MAX:
            critical_issues.append(f"CRITICAL: THD {thd:.4f} exceeds {self.THD_MAX}")

        if latency_ms > self.LATENCY_MAX_MS:
            warnings.append(
                "WARNING: Latency "
                f"{latency_ms}ms exceeds soft limit {self.LATENCY_MAX_MS}ms"
            )

        return build_validation_result(
            audio_output=audio_output,
            critical_issues=critical_issues,
            warnings=warnings,
            latency_ms=latency_ms,
            thd=thd,
        )


__all__ = ["AudioConstraintValidator"]
