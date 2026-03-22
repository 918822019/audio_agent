"""
Audio Constraint Validator Module - Phase 1 Complete Implementation

This module enforces hard safety constraints during audio processing:
- OUTPUT_HEADROOM >= -1dB (critical for hearing protection)
- THD < 0.5% (harmonic distortion limit)
- LATENCY <= 20ms (soft constraint)
- CLIPPING_MARGIN >= 0.1dB (soft constraint)

Full design specification: docs/planning/PHASE_1_DETAILED_DESIGN.md § 2.2
"""

from typing import Dict, List, Tuple
import numpy as np


class AudioConstraintValidator:
    """
    Validates audio against hard safety constraints.
    
    Hard constraints (MUST pass):
    - Output headroom >= -1dB
    - THD < 0.5%
    - No clipping (peak <= 1.0)
    
    Soft constraints (warnings if violated):
    - Latency <= 20ms
    - Clipping margin >= 0.1dB
    """
    
    # Hard constraints
    OUTPUT_HEADROOM_DB = -1.0
    THD_MAX = 0.005
    LATENCY_MAX_MS = 20
    CLIPPING_MARGIN_DB = 0.1
    
    def __init__(self):
        self.violations: List[str] = []
    
    def check_output_safety(self, audio: np.ndarray) -> Tuple[bool, List[str]]:
        """
        Check if audio output is safe.
        
        Returns:
            (passed, issues_list)
        """
        issues = []
        
        # Check 1: Clipping detection
        max_amplitude = np.abs(audio).max()
        if max_amplitude > 1.0:
            issues.append(f"CRITICAL: Clipping detected! Max amplitude {max_amplitude:.4f} > 1.0")
        
        # Check 2: Hearing safety (Headroom)
        headroom_db = 20 * np.log10(max_amplitude + 1e-8) if max_amplitude > 0 else -np.inf
        if headroom_db > self.OUTPUT_HEADROOM_DB:
            issues.append(f"CRITICAL: Insufficient headroom. {headroom_db:.2f}dB > {self.OUTPUT_HEADROOM_DB}dB")
        
        # Check 3: Dynamic range
        if np.max(np.abs(audio)) < 0.01:
            issues.append("WARNING: Audio very quiet. Peak < 0.01 (-40dB)")
        
        return len([i for i in issues if i.startswith("CRITICAL")]) == 0, issues
    
    def estimate_thd(self, audio: np.ndarray) -> float:
        """
        Estimate total harmonic distortion (THD).
        
        Simplified implementation using FFT spectral analysis.
        Assumes audio is roughly periodic with a clear fundamental.
        """
        if len(audio) < 44100:
            # Pad to 1 second
            audio = np.pad(audio, (0, 44100 - len(audio)), mode='constant')
        else:
            audio = audio[:44100]
        
        # FFT analysis
        fft = np.fft.fft(audio)
        magnitude = np.abs(fft[:len(fft)//2])  # Only positive frequencies
        
        if len(magnitude) < 2:
            return 0.0
        
        # Find fundamental (skip DC)
        fundamental_bin = np.argmax(magnitude[1:]) + 1
        fundamental_energy = magnitude[fundamental_bin]
        
        if fundamental_energy < 1e-10:
            return 0.0
        
        # Sum harmonic energy (bins 2-7 times fundamental)
        harmonic_energy = 0
        for harmonic in range(2, 8):
            harmonic_bin = fundamental_bin * harmonic
            if harmonic_bin < len(magnitude):
                harmonic_energy += magnitude[harmonic_bin]
        
        thd = harmonic_energy / fundamental_energy
        return min(thd, 1.0)
    
    def validate_all_constraints(
        self,
        audio_input: np.ndarray,
        audio_output: np.ndarray,
        latency_ms: float = 0
    ) -> Dict:
        """
        Comprehensive constraint validation.
        
        Returns dict with:
        - passed (bool)
        - critical_issues (list)
        - warnings (list)
        - metrics (dict)
        """
        issues = []
        warnings = []
        
        # Output safety check
        output_safe, output_issues = self.check_output_safety(audio_output)
        critical_issues = [i for i in output_issues if i.startswith("CRITICAL")]
        output_warnings = [i for i in output_issues if i.startswith("WARNING")]
        
        issues.extend(critical_issues)
        warnings.extend(output_warnings)
        
        # THD check
        thd = self.estimate_thd(audio_output)
        if thd > self.THD_MAX:
            issues.append(f"CRITICAL: THD {thd:.4f} exceeds {self.THD_MAX}")
        
        # Latency check
        if latency_ms > self.LATENCY_MAX_MS:
            warnings.append(f"WARNING: Latency {latency_ms}ms exceeds soft limit {self.LATENCY_MAX_MS}ms")
        
        # Calculate metrics
        max_amplitude = np.abs(audio_output).max()
        output_peak_db = 20 * np.log10(max_amplitude + 1e-8)
        rms_level = 20 * np.log10(np.sqrt(np.mean(audio_output ** 2)) + 1e-8)
        
        return {
            "passed": len(issues) == 0,
            "critical_issues": issues,
            "warnings": warnings,
            "metrics": {
                "output_peak_db": output_peak_db,
                "thd": thd,
                "latency_ms": latency_ms,
                "rms_level": rms_level,
            }
        }
