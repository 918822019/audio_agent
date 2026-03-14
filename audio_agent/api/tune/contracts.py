from __future__ import annotations

from dataclasses import dataclass
from typing import Any


STYLE_TARGET_CENTER_DB: dict[str, float] = {
    "natural_chat": -47.0,
    "clear_bright": -44.0,
    "warm_close": -40.0,
    "radio_host": -42.0,
}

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


@dataclass(slots=True)
class TuneRequestDefaults:
    mode: str = "agent"
    max_steps: int = 5
    min_step_ms: int = 120
    use_llm: str = "true"
    prompt: str = ""
    llm_api_key: str = ""
