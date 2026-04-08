# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/capabilities.py
"""提供运行时启动所需的硬件能力信息。

本模块会探测可用硬件后端，并报告哪些“设备配置修改类”操作受支持。

返回结构可 JSON 序列化，可直接放入服务能力发现/声明载荷。
"""

from typing import Any, Dict
import sys


# 函数 `_safe_import`：自动注释模板，需补充详细说明（Google 风格）。
def _safe_import(module_name: str):
    try:
        mod = __import__(module_name, fromlist=["*"])
        return mod
    except Exception:
        return None


# 函数 `get_hardware_capabilities`：自动注释模板，需补充详细说明（Google 风格）。
def get_hardware_capabilities() -> Dict[str, Any]:
        """返回描述可用硬件操作能力的字典。

        关键字段：
      - platform: sys.platform
      - backends: map backend_name ->
        {available, set_default_input, set_default_output}
    """
    backends: Dict[str, Dict[str, bool]] = {}
    capabilities: Dict[str, Any] = {
        "platform": sys.platform,
        "backends": backends,
    }

    core = _safe_import("audio_agent.hardware.backends.coreaudio_backend")
    if core is not None:
        core_backend = getattr(core, "CoreAudioBackend", object)
        set_in = hasattr(core_backend, "set_default_input")
        set_out = hasattr(
            core_backend,
            "set_default_output",
        )
        helper_ok = getattr(core, "_coreaudio_util", None) is not None
        backends["coreaudio"] = {
            "available": True,
            "set_default_input": bool(set_in and helper_ok),
            "set_default_output": bool(set_out and helper_ok),
        }
    else:
        backends["coreaudio"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    win = _safe_import("audio_agent.hardware.backends.windows_backend")
    if win is not None:
        win_backend = getattr(win, "WindowsBackend", object)
        helper_ok = getattr(win, "_windows_util", None) is not None
        set_in = hasattr(win_backend, "set_default_input")
        set_out = hasattr(win_backend, "set_default_output")
        backends["windows"] = {
            "available": True,
            "set_default_input": bool(set_in and helper_ok),
            "set_default_output": bool(set_out and helper_ok),
        }
    else:
        backends["windows"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    linux = _safe_import("audio_agent.hardware.backends.linux_backend")
    if linux is not None:
        linux_backend = getattr(linux, "LinuxBackend", object)
        set_in = hasattr(linux_backend, "set_default_input")
        set_out = hasattr(linux_backend, "set_default_output")
        backends["linux"] = {
            "available": True,
            "set_default_input": bool(set_in),
            "set_default_output": bool(set_out),
        }
    else:
        backends["linux"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    sd_mod = _safe_import("audio_agent.hardware.backends.sounddevice_backend")
    if sd_mod is not None:
        backends["sounddevice"] = {
            "available": True,
            "set_default_input": False,
            "set_default_output": False,
        }
    else:
        backends["sounddevice"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    mock = _safe_import("audio_agent.hardware.backends.mock_backend")
    if mock is not None:
        backends["mock"] = {
            "available": True,
            "set_default_input": True,
            "set_default_output": True,
        }
    else:
        backends["mock"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    return capabilities


if __name__ == "__main__":
    import json

    print(json.dumps(get_hardware_capabilities(), indent=2))
