import importlib

import numpy as np

from audio_agent.analysis.constraints import AudioConstraintValidator


def test_constraint_compat_module_reexports_constraints_symbol():
    compat_module = importlib.import_module("audio_agent.analysis.constraint_validator")
    constraints_module = importlib.import_module("audio_agent.analysis.constraints")

    assert (
        compat_module.AudioConstraintValidator
        is constraints_module.AudioConstraintValidator
    )


def test_analysis_package_exposes_constraints_subpackage():
    import audio_agent.analysis as analysis

    assert analysis.constraints.AudioConstraintValidator is AudioConstraintValidator


def test_constraint_validator_basic_flow():
    validator = AudioConstraintValidator()
    audio = 0.2 * np.sin(np.linspace(0.0, 10.0 * np.pi, 2048, dtype=np.float64))

    result = validator.validate_all_constraints(
        audio_input=audio,
        audio_output=audio,
        latency_ms=0,
    )

    assert isinstance(result["passed"], bool)
    assert "critical_issues" in result
    assert "warnings" in result
    assert result["metrics"]["latency_ms"] == 0


def test_constraint_validator_detects_clipping():
    validator = AudioConstraintValidator()
    clipped = np.array([0.0, 1.2, -1.1, 0.0], dtype=np.float64)

    result = validator.validate_all_constraints(
        audio_input=clipped,
        audio_output=clipped,
        latency_ms=0,
    )

    assert not result["passed"]
    assert any("Clipping detected" in issue for issue in result["critical_issues"])
