"""
LLM Function Calling Schema Generator - Phase 1 Implementation

This module generates standardized Function Calling schemas for LLM integration.
Enables Claude, GPT, and other LLMs to call DSP operators via structured parameters.

Full design specification: docs/planning/PHASE_1_DETAILED_DESIGN.md § 2.3
"""

import json
from typing import Dict, List, Any, Optional
from audio_agent.analysis.dsp_operators import (
    CompressorOperator,
    EQOperator,
    ReverbOperator,
    LimiterOperator,
)


class ToolCallingSchemaGenerator:
    """
    Generates OpenAI-compatible Function Calling schemas for LLM integration.

    These schemas allow LLMs to generate structured parameters for DSP operations.
    """

    @staticmethod
    def compressor_schema() -> Dict[str, Any]:
        """Generate Function schema for CompressorOperator."""
        return {
            "name": "apply_compressor",
            "description": "Apply dynamic range compression to audio for leveling and taming peaks.",
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold_db": {
                        "type": "number",
                        "description": "Compression threshold in dB (-60 to 0)",
                        "minimum": -60,
                        "maximum": 0,
                    },
                    "ratio": {
                        "type": "number",
                        "description": "Compression ratio (1.0 = no compression, 8.0 = max)",
                        "minimum": 1.0,
                        "maximum": 8.0,
                    },
                    "attack_ms": {
                        "type": "number",
                        "description": "Attack time in milliseconds (0.01 to 500)",
                        "minimum": 0.01,
                        "maximum": 500,
                    },
                    "release_ms": {
                        "type": "number",
                        "description": "Release time in milliseconds (10 to 1000)",
                        "minimum": 10,
                        "maximum": 1000,
                    },
                    "makeup_gain_db": {
                        "type": "number",
                        "description": "Makeup gain in dB (-12 to 12)",
                        "minimum": -12,
                        "maximum": 12,
                    },
                },
                "required": ["threshold_db", "ratio"],
            },
        }

    @staticmethod
    def eq_band_schema() -> Dict[str, Any]:
        """Generate Function schema for adding EQ band."""
        return {
            "name": "add_eq_band",
            "description": "Add a parametric EQ band to shape frequency response.",
            "parameters": {
                "type": "object",
                "properties": {
                    "center_frequency_hz": {
                        "type": "number",
                        "description": "Center frequency in Hz (20 to 20000)",
                        "minimum": 20,
                        "maximum": 20000,
                    },
                    "gain_db": {
                        "type": "number",
                        "description": "Gain in dB (-12 to 12)",
                        "minimum": -12,
                        "maximum": 12,
                    },
                    "q_factor": {
                        "type": "number",
                        "description": "Q factor / bandwidth (0.1 to 10)",
                        "minimum": 0.1,
                        "maximum": 10,
                    },
                },
                "required": ["center_frequency_hz", "gain_db", "q_factor"],
            },
        }

    @staticmethod
    def reverb_schema() -> Dict[str, Any]:
        """Generate Function schema for ReverbOperator."""
        return {
            "name": "apply_reverb",
            "description": "Apply reverb for spatial effects and ambience.",
            "parameters": {
                "type": "object",
                "properties": {
                    "room_size": {
                        "type": "number",
                        "description": "Room size (0.0 = small, 1.0 = large)",
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                    "damping": {
                        "type": "number",
                        "description": "Damping factor (0.0 = bright, 1.0 = dark)",
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                    "wet_level": {
                        "type": "number",
                        "description": "Wet signal level (0.0 to 1.0)",
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                    "dry_level": {
                        "type": "number",
                        "description": "Dry signal level (0.0 to 1.0)",
                        "minimum": 0.0,
                        "maximum": 1.0,
                    },
                },
                "required": ["room_size", "damping"],
            },
        }

    @staticmethod
    def limiter_schema() -> Dict[str, Any]:
        """Generate Function schema for LimiterOperator."""
        return {
            "name": "apply_limiter",
            "description": "Apply peak limiter to prevent clipping and protect hearing.",
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold_db": {
                        "type": "number",
                        "description": "Limiter threshold in dB (-20 to 0). Default -1dB for safety.",
                        "minimum": -20,
                        "maximum": 0,
                    },
                    "release_ms": {
                        "type": "number",
                        "description": "Release time in milliseconds (1 to 1000)",
                        "minimum": 1,
                        "maximum": 1000,
                    },
                },
                "required": [],
            },
        }

    @staticmethod
    def get_all_schemas() -> List[Dict[str, Any]]:
        """Get all available DSP operator schemas."""
        return [
            ToolCallingSchemaGenerator.compressor_schema(),
            ToolCallingSchemaGenerator.eq_band_schema(),
            ToolCallingSchemaGenerator.reverb_schema(),
            ToolCallingSchemaGenerator.limiter_schema(),
        ]

    @staticmethod
    def get_system_prompt() -> str:
        """
        Generate system prompt for LLM that uses DSP tools.

        This prompt instructs the LLM on how to use the audio tools effectively.
        """
        return """You are an expert audio engineer LLM assistant. You have access to professional-grade DSP tools to help users improve audio quality.

## Tool Usage Guidelines

### Safety First
- ALWAYS apply a limiter with threshold -1dB when processing to prevent hearing damage
- Never set parameters outside the specified ranges
- Always prefer conservative settings when unsure

### Audio Processing Strategy
1. **Analyze**: Understand the problem (too quiet, too muddy, too bright, etc.)
2. **Process**: Apply appropriate tools in this order: EQ → Compressor → Reverb → Limiter
3. **Validate**: Check that output levels are safe (-1dB headroom minimum)

### Common Problems and Solutions

**Problem: Audio too quiet**
- Solution: Use compressor (lower threshold, higher ratio) then apply makeup gain

**Problem: Audio too muddy**
- Solution: Use EQ to cut low-mid frequencies (200-500Hz, -3dB to -6dB)

**Problem: Audio too thin**
- Solution: Use EQ to boost bass (60-120Hz, +3dB to +6dB)

**Problem: Audio too bright/harsh**
- Solution: Use EQ to cut high frequencies (5kHz-8kHz, -3dB to -6dB)

**Problem: Audio lacks space/depth**
- Solution: Apply reverb (room_size 0.5, damping 0.5, wet 0.2)

### Parameter Ranges (Hard Safety Limits)
- Compressor threshold: -60dB to 0dB
- Compressor ratio: 1:1 to 8:1
- EQ gain: -12dB to +12dB
- Limiter threshold: NEVER above -1dB (hearing protection)

### Best Practices
- Document your choices: "I'm applying X because Y"
- Make incremental changes, don't apply extreme settings
- Always suggest the limiter as final safety step
- Explain technical terms in user-friendly language

Remember: Your goal is to help achieve audio goals while protecting the user's hearing."""

    @staticmethod
    def validate_tool_call(tool_name: str, params: Dict[str, Any]) -> tuple[bool, str]:
        """
        Validate a tool call before execution.

        Args:
            tool_name: Name of the tool (e.g., 'apply_compressor')
            params: Parameters dictionary

        Returns:
            (valid, error_message)
        """
        if tool_name == "apply_compressor":
            compressor = CompressorOperator()
            return compressor.validate_params(params)

        elif tool_name == "add_eq_band":
            eq = EQOperator()
            params_dict = {
                "center_frequency_hz": params.get("center_frequency_hz"),
                "gain_db": params.get("gain_db"),
                "q_factor": params.get("q_factor"),
            }
            return eq.validate_params(params_dict)

        elif tool_name == "apply_reverb":
            reverb = ReverbOperator()
            return reverb.validate_params(params)

        elif tool_name == "apply_limiter":
            limiter = LimiterOperator()
            return limiter.validate_params(params)

        else:
            return False, f"Unknown tool: {tool_name}"


class LLMToolIntegration:
    """
    Bridge between LLM tool calls and actual DSP processing.

    Converts LLM-generated tool calls into actual audio processing operations.
    """

    def __init__(self):
        self.schema_gen = ToolCallingSchemaGenerator()
        self.compressor = CompressorOperator()
        self.eq = EQOperator()
        self.reverb = ReverbOperator()
        self.limiter = LimiterOperator()

    def execute_tool_call(
        self, tool_name: str, params: Dict[str, Any]
    ) -> tuple[bool, str]:
        """
        Execute a tool call and apply it to audio.

        Args:
            tool_name: Name of the tool
            params: Parameters from LLM

        Returns:
            (success, message)
        """
        # Validate first
        valid, err_msg = ToolCallingSchemaGenerator.validate_tool_call(
            tool_name, params
        )
        if not valid:
            return False, f"Parameter validation failed: {err_msg}"

        # Execute
        try:
            if tool_name == "apply_compressor":
                self.compressor.set_params(**params)
                return True, "Compressor configured successfully"

            elif tool_name == "add_eq_band":
                success, msg = self.eq.add_band(
                    params["center_frequency_hz"], params["gain_db"], params["q_factor"]
                )
                return success, msg

            elif tool_name == "apply_reverb":
                self.reverb.set_params(**params)
                return True, "Reverb configured successfully"

            elif tool_name == "apply_limiter":
                self.limiter.set_params(**params)
                return (
                    True,
                    "Limiter configured successfully (safety threshold enforced)",
                )

            else:
                return False, f"Unknown tool: {tool_name}"

        except Exception as e:
            return False, f"Error executing {tool_name}: {str(e)}"

    def get_tools_for_prompt(self) -> Dict[str, Any]:
        """Get formatted tools for Claude/GPT system prompt."""
        return {
            "type": "function",
            "tools": ToolCallingSchemaGenerator.get_all_schemas(),
        }
