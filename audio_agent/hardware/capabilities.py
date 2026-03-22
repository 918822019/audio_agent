"""Provide hardware capability information for runtime startup.

This module inspects available hardware backends and reports which
operations that modify audio device configuration are supported.

The returned structure is JSON-serializable and can be included in
service capabilities/discovery payloads.
"""

from typing import Any, Dict
import sys


def _safe_import(module_name: str):
    try:
        mod = __import__(module_name, fromlist=["*"])
        return mod
    except Exception:
        return None


def get_hardware_capabilities() -> Dict[str, Any]:
    """Return a dict describing which hardware operations are available.

    Keys:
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
