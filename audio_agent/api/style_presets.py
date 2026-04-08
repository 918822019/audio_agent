# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/api/style_presets.py
from __future__ import annotations

from typing import Any


STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "natural_chat": {
        "name": "自然聊天",
        "description": "轻处理，优先自然和耐听。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.08,
            "freq": 220.0,
            "sweep_end": 4000.0,
        },
        "tuning": {
            "gain_db": 3,
            "eq": "低频轻切，高中频基本保持",
            "compressor": "2:1 轻压缩",
            "noise_control": "轻度降噪",
        },
        "target": {"rms_min_db": -56.0, "rms_max_db": -38.0},
        "eq_target": {"eq_low_db": -1.0, "eq_presence_db": 0.5},
    },
    "clear_bright": {
        "name": "清晰通透",
        "description": "突出咬字和清晰度，适合聊天与带货。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.1,
            "freq": 1800.0,
            "sweep_end": 6000.0,
        },
        "tuning": {
            "gain_db": 4,
            "eq": "削 200~350Hz，提 2k~4kHz",
            "compressor": "3:1 中等压缩",
            "noise_control": "中度降噪",
        },
        "target": {"rms_min_db": -54.0, "rms_max_db": -34.0},
        "eq_target": {"eq_low_db": -2.0, "eq_presence_db": 3.0},
    },
    "warm_close": {
        "name": "厚重贴耳",
        "description": "强调近讲感和厚度，适合陪伴类直播。",
        "virtual_config": {
            "waveform": "sine",
            "amplitude": 0.12,
            "freq": 180.0,
            "sweep_end": 2500.0,
        },
        "tuning": {
            "gain_db": 5,
            "eq": "补 120~220Hz，压 4kHz 以上尖锐感",
            "compressor": "4:1 中强压缩",
            "noise_control": "门限略高，收环境声",
        },
        "target": {"rms_min_db": -50.0, "rms_max_db": -30.0},
        "eq_target": {"eq_low_db": 3.0, "eq_presence_db": -1.5},
    },
    "radio_host": {
        "name": "直播电台感",
        "description": "稳定、贴耳、存在感强，适合主持型播报。",
        "virtual_config": {
            "waveform": "sweep",
            "amplitude": 0.11,
            "freq": 120.0,
            "sweep_end": 5000.0,
        },
        "tuning": {
            "gain_db": 4,
            "eq": "低切 80Hz，提 1.5k~3kHz，轻压齿音",
            "compressor": "4:1 稳态压缩",
            "noise_control": "中度降噪 + 轻门限",
        },
        "target": {"rms_min_db": -52.0, "rms_max_db": -32.0},
        "eq_target": {"eq_low_db": -1.5, "eq_presence_db": 2.5},
    },
}


    return STYLE_PRESETS.get(style_id)
    """获取style preset。自动生成注释，请校验并补充。
    
    Args:
        style_id (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """


def target_center_db(style_id: str) -> float | None:
    """执行 `target_center_db` 相关逻辑。自动生成注释，请校验并补充。
    
    Args:
        style_id (Any): 参数说明。
    
    Returns:
        Any: 返回值说明。
    """
    preset = get_style_preset(style_id)
    if not isinstance(preset, dict):
        return None
    try:
        target = preset["target"]
        rms_min = float(target["rms_min_db"])
        rms_max = float(target["rms_max_db"])
    except Exception:
        return None
    return (rms_min + rms_max) / 2.0


# 函数 `eq_target`：自动注释模板，需补充详细说明（Google 风格）。
def eq_target(style_id: str) -> dict[str, float]:
    """返回风格对应的 EQ 目标参数，无匹配时返回零值。"""
    preset = get_style_preset(style_id)
    default = {"eq_low_db": 0.0, "eq_presence_db": 0.0}
    if not isinstance(preset, dict):
        return default
    eq = preset.get("eq_target")
    if not isinstance(eq, dict):
        return default
    return {
        "eq_low_db": float(eq.get("eq_low_db", 0.0)),
        "eq_presence_db": float(eq.get("eq_presence_db", 0.0)),
    }
