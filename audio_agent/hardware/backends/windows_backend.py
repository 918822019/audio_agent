"""Windows 后端：优先使用 `sounddevice`（PortAudio/WASAPI），作为 WASAPI/ASIO 的实用回退实现。

实现要点：
- 若可用，优先选择 hostapi 名称中包含 "WASAPI" 的 hostapi（Windows 上通常为低延迟路径）。
- 提供与抽象层兼容的接口；不依赖系统特权。
"""

from typing import Any, Iterable, Optional

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - optional dependency
    sd = None

from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


class WindowsBackend(AudioHardwareInterface):
    def __init__(self, preferred_hostapi: Optional[str] = "WASAPI") -> None:
        if sd is None:
            raise RuntimeError(
                "sounddevice not available; install via pip install sounddevice"
            )
        self._preferred_hostapi = preferred_hostapi
        self._hostapi_id = self._select_hostapi(preferred_hostapi)

    def _select_hostapi(self, name_substring: Optional[str]) -> Optional[int]:
        if name_substring is None:
            return None
        try:
            for i, h in enumerate(sd.hostapis()):
                if name_substring.lower() in h["name"].lower():
                    return i
        except Exception:
            pass
        return None

    def list_devices(self) -> Iterable[AudioDeviceInfo]:
        """Yield devices reported by sounddevice/PortAudio on Windows."""
        for d in sd.query_devices():
            yield AudioDeviceInfo(d)

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """Return default input device info or ``None`` on error."""
        try:
            idx = sd.default.device[0]
            if idx is None:
                return None
            return AudioDeviceInfo(sd.query_devices(idx))
        except Exception:
            return None

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """Return default output device info or ``None`` on error."""
        try:
            idx = sd.default.device[1]
            if idx is None:
                return None
            return AudioDeviceInfo(sd.query_devices(idx))
        except Exception:
            return None

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """Return device info for ``device_id`` (delegates to sounddevice)."""
        return AudioDeviceInfo(sd.query_devices(device_id))

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """Return True if the device supports ``rate`` (input/output).

        Wraps sounddevice checks and returns False only if both input and
        output checks fail.
        """
        try:
            sd.check_input_settings(device=device_id, samplerate=rate)
            return True
        except Exception:
            try:
                sd.check_output_settings(device=device_id, samplerate=rate)
                return True
            except Exception:
                return False

    def open_input_stream(self, device_id: Any, samplerate: float, channels: int):
        """Return a sounddevice ``InputStream`` configured for the hostapi.

        Preferred hostapi (e.g., WASAPI) will be applied when available.
        """
        kwargs = dict(device=device_id, samplerate=samplerate, channels=channels)
        if self._hostapi_id is not None:
            kwargs["hostapi"] = self._hostapi_id
        return sd.InputStream(**kwargs)
