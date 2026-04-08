# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/contracts/result_models.py
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping


    return dict(value) if isinstance(value, Mapping) else {}
    """执行 `_as_dict` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


    return list(value) if isinstance(value, list) else []
    """执行 `_as_list` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        value (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


def _compact(data: dict[str, Any]) -> dict[str, Any]:
    """执行 `_compact` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        data (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    return {key: value for key, value in data.items() if value is not None}


@dataclass(frozen=True)
class TuneServiceResult:
    """执行 `TuneServiceResult` 相关逻辑。自动生成注释，请校验并补充。
    """
    raw: dict[str, Any]
    ok: bool
    mode: str | None
    history: list[Any]
    actions: list[Any]
    request: dict[str, Any]
    evaluation: dict[str, Any]
    auto_judge: dict[str, Any]
    features: dict[str, Any]
    tuning_profile: dict[str, Any]
    error: dict[str, Any]
    stop_reason: str | None
    best_step: int | None
    best_score: float | None

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> TuneServiceResult:
        """执行 `from_dict` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            raw (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        data = _as_dict(raw)
        best_step = data.get("best_step")
        best_score = data.get("best_score")
        mode = data.get("mode")
        return cls(
            raw=data,
            ok=bool(data.get("ok")),
            mode=(str(mode) if mode is not None else None),
            history=_as_list(data.get("history")),
            actions=_as_list(data.get("actions")),
            request=_as_dict(data.get("request")),
            evaluation=_as_dict(data.get("evaluation")),
            auto_judge=_as_dict(data.get("auto_judge")),
            features=_as_dict(data.get("features")),
            tuning_profile=_as_dict(data.get("tuning_profile")),
            error=_as_dict(data.get("error")),
            stop_reason=(
                str(data.get("stop_reason"))
                if data.get("stop_reason") is not None
                else None
            ),
            best_step=best_step if isinstance(best_step, int) else None,
            best_score=(
                float(best_score) if isinstance(best_score, (int, float)) else None
            ),
        )

    @property
    def history_count(self) -> int:
        """执行 `history_count` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return len(self.history)

    @property
    def actions_count(self) -> int:
        """执行 `actions_count` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return len(self.actions)

    def to_dict(self) -> dict[str, Any]:
        """执行 `to_dict` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return dict(self.raw)


@dataclass(frozen=True)
class ABJudgeServiceResult:
    """执行 `ABJudgeServiceResult` 相关逻辑。自动生成注释，请校验并补充。
    """
    raw: dict[str, Any]
    ok: bool
    winner: str | None
    confidence: float | None
    elapsed_ms: float | None
    scores: dict[str, Any]
    reason: str | None
    error: dict[str, Any]

    @classmethod
    def from_dict(cls, raw: Mapping[str, Any] | None) -> ABJudgeServiceResult:
        """执行 `from_dict` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            raw (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        data = _as_dict(raw)
        confidence = data.get("confidence")
        elapsed_ms = data.get("elapsed_ms")
        winner = data.get("winner")
        reason = data.get("reason")
        return cls(
            raw=data,
            ok=bool(data.get("ok")),
            winner=(str(winner) if winner is not None else None),
            confidence=(
                float(confidence) if isinstance(confidence, (int, float)) else None
            ),
            elapsed_ms=(
                float(elapsed_ms) if isinstance(elapsed_ms, (int, float)) else None
            ),
            scores=_as_dict(data.get("scores")),
            reason=(str(reason) if reason is not None else None),
            error=_as_dict(data.get("error")),
        )

    def to_dict(self) -> dict[str, Any]:
        """执行 `to_dict` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return dict(self.raw)


@dataclass(frozen=True)
class TuneChainSummary:
    """执行 `TuneChainSummary` 相关逻辑。自动生成注释，请校验并补充。
    """
    ok: bool
    endpoint: str
    requested_mode: str
    resolved_mode: str
    service_ok: bool
    total_elapsed_ms: float
    steps: int | None = None
    actions: int | None = None
    fit: str | None = None
    stop_reason: str | None = None
    best_step: int | None = None
    best_score: float | None = None
    llm_invalid_count: int | None = None
    forced_numeric_count: int | None = None
    error: Any = None
    error_code: str | None = None

    def to_payload(self) -> dict[str, Any]:
        """执行 `to_payload` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return _compact(
            {
                "ok": self.ok,
                "endpoint": self.endpoint,
                "requested_mode": self.requested_mode,
                "resolved_mode": self.resolved_mode,
                "service_ok": self.service_ok,
                "steps": self.steps,
                "actions": self.actions,
                "fit": self.fit,
                "stop_reason": self.stop_reason,
                "best_step": self.best_step,
                "best_score": self.best_score,
                "llm_invalid_count": self.llm_invalid_count,
                "forced_numeric_count": self.forced_numeric_count,
                "error": self.error,
                "error_code": self.error_code,
                "total_elapsed_ms": self.total_elapsed_ms,
            }
        )


@dataclass(frozen=True)
class TuneTraceSummary:
    """执行 `TuneTraceSummary` 相关逻辑。自动生成注释，请校验并补充。
    """
    ok: bool
    mode: str | None
    history_len: int
    actions_len: int
    history_head: Any
    actions_head: Any
    features: Any
    evaluation: Any
    tuning_profile: Any
    auto_judge: Any
    has_audio_base64: bool
    audio_base64_len: int

    def to_fields(self) -> dict[str, Any]:
        """执行 `to_fields` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return {
            "ok": self.ok,
            "steps": self.history_len,
            "actions": self.actions_len,
            "mode": self.mode,
        }

    def to_io_out(self) -> dict[str, Any]:
        """执行 `to_io_out` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return {
            "ok": self.ok,
            "mode": self.mode,
            "history_len": self.history_len,
            "actions_len": self.actions_len,
            "history_head": self.history_head,
            "actions_head": self.actions_head,
            "features": self.features,
            "evaluation": self.evaluation,
            "tuning_profile": self.tuning_profile,
            "auto_judge": self.auto_judge,
            "has_audio_base64": self.has_audio_base64,
            "audio_base64_len": self.audio_base64_len,
        }


@dataclass(frozen=True)
class ABJudgeTraceSummary:
    """执行 `ABJudgeTraceSummary` 相关逻辑。自动生成注释，请校验并补充。
    """
    ok: bool
    winner: str | None
    confidence: float | None
    elapsed_ms: float | None
    scores: Any
    reason_preview: str

    def to_io_out(self) -> dict[str, Any]:
        """执行 `to_io_out` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return {
            "ok": self.ok,
            "winner": self.winner,
            "confidence": self.confidence,
            "elapsed_ms": self.elapsed_ms,
            "scores": self.scores,
            "reason_preview": self.reason_preview,
        }


__all__ = [
    "TuneServiceResult",
    "ABJudgeServiceResult",
    "TuneChainSummary",
    "TuneTraceSummary",
    "ABJudgeTraceSummary",
]
