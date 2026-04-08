# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/tune/contracts.py
from __future__ import annotations

from typing import Any

# =========================================================
# 风格目标响度中心（Style -> Target Center dB）
# =========================================================
# 教学说明：
# 1) 这里定义的是“目标中心值”，不是允许区间；
# 2) orchestrator / profile_optimizer 会围绕该中心做误差收敛；
# 3) 数值越大（例如 -40 比 -47 大）意味着目标更“响”。
#
# 当前四种风格：
# - natural_chat : 自然聊天（相对保守）
# - clear_bright : 清晰通透（通常略亮、略响）
# - warm_close   : 厚重贴耳（通常更近、更满）
# - radio_host   : 电台主持（稳定且有存在感）
STYLE_TARGET_CENTER_DB: dict[str, float] = {
    "natural_chat": -47.0,
    "clear_bright": -44.0,
    "warm_close": -40.0,
    "radio_host": -42.0,
}

# =========================================================
# Prompt 关键词提示词典（Style Prompt Hints）
# =========================================================
# 用途：
# - prompt_parser.style_from_prompt() 的规则匹配数据源；
# - 当 LLM 不可用时可稳定 fallback。
#
# 字段解释：
# - keywords: 该风格常见关键词（中英文混合）
# - weight  : 权重，命中一个关键词累加该分值
#
# 设计建议：
# - 若误判偏多，优先调整关键词集合与 weight；
# - 尽量避免多个风格共享过多高权重词，降低歧义。
STYLE_PROMPT_HINTS: dict[str, dict[str, Any]] = {
    "natural_chat": {
        "keywords": ["自然", "聊天", "轻松", "casual", "natural"],
        "weight": 1.0,
    },
    "clear_bright": {
        "keywords": ["清晰", "通透", "明亮", "clear", "bright"],
        "weight": 1.15,
    },
    "warm_close": {
        "keywords": [
            "温暖",
            "厚",
            "贴耳",
            "御姐",
            "御姐音",
            "磁性",
            "低沉",
            "warm",
            "close",
            "deep",
        ],
        "weight": 1.15,
    },
    "radio_host": {
        "keywords": [
            "电台",
            "主持",
            "播报",
            "主播",
            "radio",
            "host",
            "broadcast",
        ],
        "weight": 1.2,
    },
}
