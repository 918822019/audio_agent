from __future__ import annotations

from typing import Any, Dict, List

from . import profile_optimizer as profile_opt

# =========================================================
# 工具注册表（给 LLM 的“可用动作菜单”）
# =========================================================
# 约定：
# - key 是工具名
# - value 包含 description + params（仅用于提示与约束说明）
#
# 这些工具并不直接执行 DSP，而是“修改 profile 参数”，再交给
# profile_optimizer.apply_agent_profile 在后续迭代中生效。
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

# =========================================================
# 工具参数白名单映射
# =========================================================
# 作用：
# - 限制每个工具允许写哪些 profile 字段；
# - 防止 LLM 返回无关/危险字段污染配置。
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
    """
    校验工具名是否合法。

    参数:
      tool_name:
        LLM 返回的工具名（可能为 None、空字符串、未知值）。

    返回:
      (resolved_name, valid)
      - 若合法：返回原工具名 + True
      - 若不合法：返回 "adjust_all" + False

    设计说明：
      这里返回默认名是为了让调用方可选地做“兜底映射”，
      但调用方通常会根据 valid=False 走数值回退，而不是直接执行 adjust_all。
    """
    name = str(tool_name or "").strip()
    if name in AGENT_TOOLS:
        return name, True
    return "adjust_all", False


def sanitize_tool_args(
    tool_name: str,
    args: dict[str, Any],
) -> tuple[dict[str, Any], bool]:
    """
    按工具白名单过滤参数键。

    参数:
      tool_name:
        已解析工具名。
      args:
        LLM 给出的参数对象。

    返回:
      (sanitized_args, has_invalid_key)
      - sanitized_args: 仅保留白名单键后的结果
      - has_invalid_key: 是否检测到非法键（用于打 error_code）

    特殊规则：
      - finish 工具仅允许 "reason" 字段。
    """
    allowed_keys = set(_TOOL_PROFILE_KEYS.get(tool_name, []))
    if tool_name == "finish":
        allowed_keys = {"reason"}

    sanitized: dict[str, Any] = {}
    has_invalid = False
    for k, v in (args or {}).items():
        if k in allowed_keys:
            sanitized[k] = v
        else:
            has_invalid = True
    return sanitized, has_invalid


def execute_tool(
    tool_name: str,
    args: dict[str, Any],
    profile: dict[str, float],
) -> dict[str, float]:
    """
    执行工具：把参数写入 profile，并统一做归一化。

    执行步骤：
      1) 复制当前 profile（不原地修改，避免副作用）；
      2) 仅按工具白名单字段写入；
      3) 尝试把值转为 float，失败则忽略该字段；
      4) 调用 normalize_agent_profile 做范围钳制与字段补全。

    参数:
      tool_name:
        工具名（应先经过 sanitize_tool_name）。
      args:
        已过滤后的参数字典（建议先 sanitize_tool_args）。
      profile:
        当前 profile。

    返回:
      更新后的合法 profile。
    """
    next_profile = dict(profile)
    for key in _TOOL_PROFILE_KEYS.get(tool_name, []):
        if key in args:
            try:
                next_profile[key] = float(args[key])
            except (TypeError, ValueError):
                # 非数字输入忽略，不中断整个工具执行
                pass
    return profile_opt.normalize_agent_profile(next_profile)
