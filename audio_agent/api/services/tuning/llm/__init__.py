# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/llm/__init__.py
"""兼容层：转发到 `audio_agent.llm.tuning.*`。"""

import sys
from importlib import import_module


adapter = import_module("audio_agent.llm.tuning.adapter")
prompt_parse = import_module("audio_agent.llm.tuning.prompt_parse")

sys.modules.setdefault(__name__ + ".adapter", adapter)
sys.modules.setdefault(__name__ + ".prompt_parse", prompt_parse)

__all__ = ["adapter", "prompt_parse"]
