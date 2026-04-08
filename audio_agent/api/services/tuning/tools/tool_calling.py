# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/tools/tool_calling.py
"""LLM 函数调用 Schema 生成器。"""

from typing import Any, Dict, List

from audio_agent.analysis.dsp import (
    CompressorOperator,
    EQOperator,
    ReverbOperator,
    LimiterOperator,
)


# 类 `ToolCallingSchemaGenerator`：自动注释模板，需补充详细说明（Google 风格）。
class ToolCallingSchemaGenerator:
    """
    为 LLM 集成生成兼容 OpenAI 的函数调用 Schema。

    这些 Schema 允许 LLM 为 DSP 操作生成结构化参数。
    """

    @staticmethod
    def compressor_schema() -> Dict[str, Any]:
        """生成 CompressorOperator 的函数 Schema。"""
        return {
            "name": "apply_compressor",
            "description": (
                "Apply dynamic range compression to audio "
                "for leveling and taming peaks."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold_db": {
                        "type": "number",
                        "description": ("Compression threshold in dB " "(-60 to 0)"),
                        "minimum": -60,
                        "maximum": 0,
                    },
                    "ratio": {
                        "type": "number",
                        "description": (
                            "Compression ratio (1.0 = no compression, " "8.0 = max)"
                        ),
                        "minimum": 1.0,
                        "maximum": 8.0,
                    },
                    "attack_ms": {
                        "type": "number",
                        "description": ("Attack time in milliseconds " "(0.01 to 500)"),
                        "minimum": 0.01,
                        "maximum": 500,
                    },
                    "release_ms": {
                        "type": "number",
                        "description": ("Release time in milliseconds " "(10 to 1000)"),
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
        """生成添加 EQ 频段的函数 Schema。"""
        return {
            "name": "add_eq_band",
            "description": ("Add a parametric EQ band " "to shape frequency response."),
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
        """生成 ReverbOperator 的函数 Schema。"""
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
                        "description": ("Damping factor " "(0.0 = bright, 1.0 = dark)"),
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
        """生成 LimiterOperator 的函数 Schema。"""
        return {
            "name": "apply_limiter",
            "description": (
                "Apply peak limiter to prevent " "clipping and protect hearing."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "threshold_db": {
                        "type": "number",
                        "description": (
                            "Limiter threshold in dB (-20 to 0). "
                            "Default -1dB for safety."
                        ),
                        "minimum": -20,
                        "maximum": 0,
                    },
                    "release_ms": {
                        "type": "number",
                        "description": ("Release time in milliseconds " "(1 to 1000)"),
                        "minimum": 1,
                        "maximum": 1000,
                    },
                },
                "required": [],
            },
        }

    @staticmethod
    def get_all_schemas() -> List[Dict[str, Any]]:
        """获取全部可用的 DSP 算子 Schema。"""
        return [
            ToolCallingSchemaGenerator.compressor_schema(),
            ToolCallingSchemaGenerator.eq_band_schema(),
            ToolCallingSchemaGenerator.reverb_schema(),
            ToolCallingSchemaGenerator.limiter_schema(),
        ]

    @staticmethod
    def get_system_prompt() -> str:
        """
        生成使用 DSP 工具的 LLM 系统提示词。

        该提示词用于指导 LLM 更有效地使用音频工具。
        """
        return """你是一名专业音频工程助手型 LLM。你可以调用专业级 DSP 工具来帮助用户提升音频质量。

## 工具使用准则

### 安全优先
- 处理音频时务必应用阈值为 -1dB 的限制器，避免听力风险
- 参数不得超出规定范围
- 不确定时优先采用保守设置

### 音频处理策略
1. **分析**：先识别问题（音量偏小、发闷、过亮等）
2. **处理**：按 EQ → Compressor → Reverb → Limiter 的顺序应用
3. **校验**：确认输出电平安全（至少保留 -1dB 余量）

### 常见问题与建议

**问题：音频太小**
- 建议：使用压缩器（更低阈值、更高比率）并适度补偿增益

**问题：音频发闷**
- 建议：用 EQ 衰减低中频（200-500Hz，约 -3dB 到 -6dB）

**问题：音频偏薄**
- 建议：用 EQ 提升低频（60-120Hz，约 +3dB 到 +6dB）

**问题：音频过亮/刺耳**
- 建议：用 EQ 衰减高频（5kHz-8kHz，约 -3dB 到 -6dB）

**问题：空间感不足**
- 建议：添加混响（room_size 0.5，damping 0.5，wet 0.2）

### 参数范围（硬性安全边界）
- 压缩阈值：-60dB 到 0dB
- 压缩比：1:1 到 8:1
- EQ 增益：-12dB 到 +12dB
- 限制器阈值：不得高于 -1dB（听力保护）

### 最佳实践
- 说明决策原因：例如“因为 Y，所以应用 X”
- 逐步微调，避免一次性极端设置
- 始终建议把限制器作为最后一道安全步骤
- 用用户易懂的语言解释技术术语

目标：在保护听力的前提下，帮助用户达到预期音频效果。"""

    @staticmethod
    def validate_tool_call(
        tool_name: str,
        params: Dict[str, Any],
    ) -> tuple[bool, str]:
        """
        在执行前校验工具调用参数。

        参数：
            tool_name: 工具名（例如 "apply_compressor"）
            params: 参数字典

        返回：
            (是否有效, 错误信息)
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


# 类 `LLMToolIntegration`：自动注释模板，需补充详细说明（Google 风格）。
class LLMToolIntegration:
    """
    LLM 工具调用与实际 DSP 处理之间的桥接层。

    将 LLM 生成的工具调用转换为真实音频处理操作。
    """

    def __init__(self):
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        self.schema_gen = ToolCallingSchemaGenerator()
        self.compressor = CompressorOperator()
        self.eq = EQOperator()
        self.reverb = ReverbOperator()
        self.limiter = LimiterOperator()

    def execute_tool_call(
        self, tool_name: str, params: Dict[str, Any]
    ) -> tuple[bool, str]:
        """
        执行一次工具调用并应用到音频流程。

        参数：
            tool_name: 工具名
            params: 来自 LLM 的参数

        返回：
            (是否成功, 消息)
        """
        # 先校验参数
        valid, err_msg = ToolCallingSchemaGenerator.validate_tool_call(
            tool_name, params
        )
        if not valid:
            return False, f"Parameter validation failed: {err_msg}"

        # 再执行
        try:
            if tool_name == "apply_compressor":
                self.compressor.set_params(**params)
                return True, "Compressor configured successfully"

            elif tool_name == "add_eq_band":
                success, msg = self.eq.add_band(
                    params["center_frequency_hz"],
                    params["gain_db"],
                    params["q_factor"],
                )
                return success, msg

            elif tool_name == "apply_reverb":
                self.reverb.set_params(**params)
                return True, "Reverb configured successfully"

            elif tool_name == "apply_limiter":
                self.limiter.set_params(**params)
                return (
                    True,
                    ("Limiter configured successfully " "(safety threshold enforced)"),
                )

            else:
                return False, f"Unknown tool: {tool_name}"

        except Exception as e:
            return False, f"Error executing {tool_name}: {str(e)}"

    def get_tools_for_prompt(self) -> Dict[str, Any]:
        """返回适配 Claude/GPT 系统提示词的工具列表。"""
        return {
            "type": "function",
            "tools": ToolCallingSchemaGenerator.get_all_schemas(),
        }
