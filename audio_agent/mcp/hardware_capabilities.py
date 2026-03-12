"""Provide hardware capability information for MCP startup.

This module inspects available hardware backends and reports which
operations that modify audio device configuration are supported and
should be advertised to agents when the MCP service starts.

The returned structure is JSON-serializable and intended to be included
in the MCP "capabilities" or discovery payload.
"""

from typing import Dict, Any
import sys


def _safe_import(module_name: str):
    try:
        mod = __import__(module_name, fromlist=["*"])
        return mod
    except Exception:
        return None


def get_hardware_capabilities() -> Dict[str, Any]:
    """Return a dict describing which hardware configuration operations
    can be performed by this runtime.

    Keys:
      - platform: sys.platform
      - backends: map backend_name -> { available: bool, set_default_input: bool, set_default_output: bool }
    """
    capabilities = {"platform": sys.platform, "backends": {}}

    # CoreAudio (macOS)
    core = _safe_import("audio_agent.hardware.backends.coreaudio_backend")
    if core is not None:
        available = True
        set_in = hasattr(getattr(core, "CoreAudioBackend", object), "set_default_input")
        set_out = hasattr(
            getattr(core, "CoreAudioBackend", object), "set_default_output"
        )
        # Also verify helper availability (ctypes fallback) if needed
        helper_ok = getattr(core, "_coreaudio_util", None) is not None
        capabilities["backends"]["coreaudio"] = {
            "available": available,
            "set_default_input": bool(set_in and helper_ok),
            "set_default_output": bool(set_out and helper_ok),
        }
    else:
        capabilities["backends"]["coreaudio"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    # Windows
    win = _safe_import("audio_agent.hardware.backends.windows_backend")
    if win is not None:
        helper_ok = getattr(win, "_windows_util", None) is not None
        set_in = hasattr(getattr(win, "WindowsBackend", object), "set_default_input")
        set_out = hasattr(getattr(win, "WindowsBackend", object), "set_default_output")
        capabilities["backends"]["windows"] = {
            "available": True,
            "set_default_input": bool(set_in and helper_ok),
            "set_default_output": bool(set_out and helper_ok),
        }
    else:
        capabilities["backends"]["windows"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    # Linux
    linux = _safe_import("audio_agent.hardware.backends.linux_backend")
    if linux is not None:
        set_in = hasattr(getattr(linux, "LinuxBackend", object), "set_default_input")
        set_out = hasattr(getattr(linux, "LinuxBackend", object), "set_default_output")
        capabilities["backends"]["linux"] = {
            "available": True,
            "set_default_input": bool(set_in),
            "set_default_output": bool(set_out),
        }
    else:
        capabilities["backends"]["linux"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    # sounddevice generic backend (read-only typically)
    sd_mod = _safe_import("audio_agent.hardware.backends.sounddevice_backend")
    if sd_mod is not None:
        capabilities["backends"]["sounddevice"] = {
            "available": True,
            "set_default_input": False,
            "set_default_output": False,
        }
    else:
        capabilities["backends"]["sounddevice"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    # mock backend (for tests)
    mock = _safe_import("audio_agent.hardware.backends.mock_backend")
    if mock is not None:
        capabilities["backends"]["mock"] = {
            "available": True,
            "set_default_input": True,
            "set_default_output": True,
        }
    else:
        capabilities["backends"]["mock"] = {
            "available": False,
            "set_default_input": False,
            "set_default_output": False,
        }

    return capabilities


if __name__ == "__main__":
    import json

    print(json.dumps(get_hardware_capabilities(), indent=2))
