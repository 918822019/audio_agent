# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/services/tuning/tools/agent_tools.py
from __future__ import annotations

from typing import Any, Dict, List

from audio_agent.api.tune import profile_optimizer as profile_opt


AGENT_TOOLS: dict[str, dict[str, Any]] = {
    "adjust_gain": {
        "description": "仅调整增益（音量）。当响度偏差为主要问题时选择。",
        "params": {"gain_db": "float [-30, 20]"},
    },
    "set_compressor": {
        "description": "调整压缩参数。当动态范围过大或过小时选择。",
        "params": {
            "compressor_ratio": "float [1, 8]",
            "compressor_threshold_db": "float [-40, -4]",
        },
    },
    "apply_eq": {
        "description": "调整均衡器。当频段能量不平衡时选择。",
        "params": {
            "eq_low_db": "float [-6, 6] 低频",
            "eq_presence_db": "float [-6, 6] 中高频",
        },
    },
    "adjust_all": {
        "description": "同时调整所有参数。需要综合调整时选择。",
        "params": {
            "gain_db": "float [-30, 20]",
            "compressor_ratio": "float [1, 8]",
            "compressor_threshold_db": "float [-40, -4]",
            "eq_low_db": "float [-6, 6]",
            "eq_presence_db": "float [-6, 6]",
        },
    },
    "finish": {
        "description": "主动判断已达目标，停止迭代。",
        "params": {"reason": "string"},
    },
}

_TOOL_PROFILE_KEYS: Dict[str, List[str]] = {
    "adjust_gain": ["gain_db"],
    "set_compressor": ["compressor_ratio", "compressor_threshold_db"],
    "apply_eq": ["eq_low_db", "eq_presence_db"],
    "adjust_all": [
        "gain_db",
        "compressor_ratio",
        "compressor_threshold_db",
        "eq_low_db",
        "eq_presence_db",
    ],
    "finish": [],
}


def sanitize_tool_name(tool_name: Any) -> tuple[str, bool]:
    """执行 `sanitize_tool_name` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        tool_name (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    name = str(tool_name or "").strip()
    if name in AGENT_TOOLS:
        return name, True
    return "adjust_all", False


def sanitize_tool_args(
    tool_name: str,
    args: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """执行 `sanitize_tool_args` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        tool_name (Any): 参数说明。
        args (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    allowed_keys = set(_TOOL_PROFILE_KEYS.get(tool_name, []))
    if tool_name == "finish":
        allowed_keys = {"reason"}

    sanitized: dict[str, Any] = {}
    has_invalid = False
    for key, value in (args or {}).items():
        if key in allowed_keys:
            sanitized[key] = value
        else:
            has_invalid = True
    return sanitized, has_invalid


def execute_tool(
    tool_name: str,
    args: dict[str, Any],
    profile: dict[str, float],
) -> dict[str, float]:
    """执行 `execute_tool` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        tool_name (Any): 参数说明。
        args (Any): 参数说明。
        profile (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    next_profile = dict(profile)
    for key in _TOOL_PROFILE_KEYS.get(tool_name, []):
        if key in args:
            try:
                next_profile[key] = float(args[key])
            except (TypeError, ValueError):
                pass
    return profile_opt.normalize_agent_profile(next_profile)
