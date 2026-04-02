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


class AudioConstraintValidator:
    """对音频执行硬性安全约束校验。"""

    OUTPUT_HEADROOM_DB = OUTPUT_HEADROOM_DB
    THD_MAX = THD_MAX
    LATENCY_MAX_MS = LATENCY_MAX_MS
    CLIPPING_MARGIN_DB = CLIPPING_MARGIN_DB

    def __init__(self):
        self.violations: list[str] = []

    def check_output_safety(
        self,
        audio: np.ndarray,
    ) -> tuple[bool, list[str]]:
        return check_output_safety(
            audio,
            output_headroom_db=self.OUTPUT_HEADROOM_DB,
        )

    def estimate_thd(self, audio: np.ndarray) -> float:
        return estimate_thd(audio)

    def validate_all_constraints(
        self,
        audio_input: np.ndarray,
        audio_output: np.ndarray,
        latency_ms: float = 0,
    ) -> dict[str, Any]:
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
