"""使用 `sounddevice` 提供的真实设备绑定（可跨平台）。

这是一个轻量包装，供在支持 sounddevice 的环境下直接使用。
"""

from typing import Any, Iterable, Optional

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - optional dependency
    sd = None

from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


class SoundDeviceBackend(AudioHardwareInterface):
    def __init__(self) -> None:
        if sd is None:
            raise RuntimeError(
                "sounddevice not available; install via pip install sounddevice"
            )

    def list_devices(self) -> Iterable[AudioDeviceInfo]:
        """Yield available devices as ``AudioDeviceInfo`` dicts.

        The generator yields a lightweight dict per device so callers can
        inspect fields such as ``name``, ``max_input_channels`` and
        ``default_samplerate`` without importing sounddevice directly.
        """
        for d in sd.query_devices():
            yield AudioDeviceInfo(d)

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """Return default input device info or ``None`` when unavailable."""
        idx = sd.default.device[0]
        if idx is None:
            return None
        return AudioDeviceInfo(sd.query_devices(idx))

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """Return default output device info or ``None`` when unavailable."""
        idx = sd.default.device[1]
        if idx is None:
            return None
        return AudioDeviceInfo(sd.query_devices(idx))

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """Return device info for ``device_id`` (delegates to sounddevice)."""
        return AudioDeviceInfo(sd.query_devices(device_id))

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """Return True if device likely supports ``rate`` for input or output.

        Uses sounddevice's check helpers and returns False only when both
        input and output checks fail.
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
        """Return a sounddevice ``InputStream`` for the given parameters.

        The caller may use the returned object as a context manager::

            with backend.open_input_stream(id, 48000, 1) as s:
                frames = s.read(1024)
        """
        return sd.InputStream(
            device=device_id, samplerate=samplerate, channels=channels
        )
