# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/mcp/__init__.py
"""历史兼容包：MCP 相关 shim 入口。"""

from audio_agent.hardware.capabilities import get_hardware_capabilities

__all__ = ["get_hardware_capabilities"]
