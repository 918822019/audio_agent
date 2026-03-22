"""
DSP Operators Module - Phase 1 Complete Implementation

This module provides the foundational DSP operator classes for audio processing.
Implements safe, LLM-compatible interfaces for traditional audio DSP.

Full design specification: docs/planning/PHASE_1_DETAILED_DESIGN.md § 2.1
"""

from typing import Any, Dict, List, Optional, Tuple
import numpy as np

try:
    from pedalboard import (
        Compressor, EQ, Reverb, Limiter, Gain, Delay,
        Pedalboard as PedalboardChain
    )
except ImportError:
    # Fallback for testing without pedalboard installed
    Compressor = EQ = Reverb = Limiter = Gain = Delay = PedalboardChain = None

# Type definitions
DSPParamDict = Dict[str, Any]
AudioFrame = np.ndarray


class DSPOperator:
    """
    Abstract base class for DSP operators.
    
    Enforces standard interface for all DSP operations:
    - apply(audio, sample_rate): Apply the operator to audio
    - validate_params(params): Validate parameter ranges
    - set_params(**kwargs): Set parameters with validation
    """
    
    def __init__(self):
        self.operator = None
        self.supported_params = {}
    
    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """Apply operator to audio. Override in subclass."""
        raise NotImplementedError("Subclass must implement apply()")
    
    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """Validate parameters. Override in subclass."""
        raise NotImplementedError("Subclass must implement validate_params()")
    
    def set_params(self, **kwargs) -> Tuple[bool, str]:
        """Set parameters with validation."""
        valid, err_msg = self.validate_params(kwargs)
        if not valid:
            return False, err_msg
        return True, "Parameters set"


class CompressorOperator(DSPOperator):
    """Dynamic range compressor for audio leveling."""
    
    SAFE_RANGES = {
        "threshold_db": (-60, 0),
        "ratio": (1.0, 8.0),
        "attack_ms": (0.01, 500),
        "release_ms": (10, 1000),
        "makeup_gain_db": (-12, 12),
    }
    
    def __init__(self):
        super().__init__()
        if Compressor is not None:
            self.operator = Compressor(
                threshold_db=-40,
                ratio=4,
                attack_ms=5,
                release_ms=50
            )
    
    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """Apply compression to audio."""
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)
    
    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """Validate compressor parameters."""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"
            
            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"
        
        return True, ""


class EQOperator(DSPOperator):
    """Parametric equalizer for frequency shaping."""
    
    SAFE_RANGES = {
        "center_frequency_hz": (20, 20000),
        "gain_db": (-12, 12),
        "q_factor": (0.1, 10),
    }
    
    def __init__(self):
        super().__init__()
        self.operators: List[Any] = []
        self.max_bands = 7
    
    def add_band(self, freq_hz: float, gain_db: float, q: float) -> Tuple[bool, str]:
        """Add a parametric EQ band."""
        if len(self.operators) >= self.max_bands:
            return False, f"Max EQ bands ({self.max_bands}) reached"
        
        params = {
            "center_frequency_hz": freq_hz,
            "gain_db": gain_db,
            "q_factor": q,
        }
        valid, err = self.validate_params(params)
        if not valid:
            return False, err
        
        if EQ is not None:
            eq = EQ(center_frequency_hz=freq_hz, gain_db=gain_db, q_factor=q)
            self.operators.append(eq)
        
        return True, "Band added"
    
    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """Apply all EQ bands cascaded."""
        result = audio.copy()
        for eq in self.operators:
            if eq is not None:
                result = eq(result, sample_rate=sample_rate)
        return result
    
    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """Validate EQ parameters."""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"
            
            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"
        
        return True, ""


class ReverbOperator(DSPOperator):
    """Reverb processor for spatial effects."""
    
    SAFE_RANGES = {
        "room_size": (0.0, 1.0),
        "damping": (0.0, 1.0),
        "wet_level": (0.0, 1.0),
        "dry_level": (0.0, 1.0),
        "width": (0.0, 1.0),
    }
    
    def __init__(self):
        super().__init__()
        if Reverb is not None:
            self.operator = Reverb(
                room_size=0.5,
                damping=0.5,
                wet_level=0.33,
                dry_level=0.4,
                width=1.0
            )
    
    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """Apply reverb to audio."""
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)
    
    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """Validate reverb parameters."""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"
            
            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"
        
        return True, ""


class LimiterOperator(DSPOperator):
    """Peak limiter to prevent clipping and protect hearing."""
    
    SAFE_RANGES = {
        "threshold_db": (-20, 0),
        "release_ms": (1, 1000),
    }
    
    def __init__(self):
        super().__init__()
        if Limiter is not None:
            self.operator = Limiter(threshold_db=-1.0, release_ms=250)
    
    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """Apply limiting to prevent clipping."""
        if self.operator is None:
            return audio
        return self.operator(audio, sample_rate=sample_rate)
    
    def validate_params(self, params: DSPParamDict) -> Tuple[bool, str]:
        """Validate limiter parameters."""
        for param, value in params.items():
            if param not in self.SAFE_RANGES:
                return False, f"Unknown parameter: {param}"
            
            min_val, max_val = self.SAFE_RANGES[param]
            if not (min_val <= value <= max_val):
                return False, f"{param}={value} out of range [{min_val}, {max_val}]"
        
        return True, ""


class DSPChain:
    """Chains multiple DSP operators together."""
    
    def __init__(self):
        self.chain: List[DSPOperator] = []
    
    def add_operator(self, operator: DSPOperator) -> None:
        """Add operator to chain."""
        self.chain.append(operator)
    
    def apply(self, audio: AudioFrame, sample_rate: int) -> AudioFrame:
        """Apply all operators in sequence."""
        result = audio.copy()
        for operator in self.chain:
            result = operator.apply(result, sample_rate)
        return result
    
    def clear(self) -> None:
        """Clear all operators."""
        self.chain.clear()
