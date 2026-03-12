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
        for d in sd.query_devices():
            yield AudioDeviceInfo(d)

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        idx = sd.default.device[0]
        if idx is None:
            return None
        return AudioDeviceInfo(sd.query_devices(idx))

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        idx = sd.default.device[1]
        if idx is None:
            return None
        return AudioDeviceInfo(sd.query_devices(idx))

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        return AudioDeviceInfo(sd.query_devices(device_id))

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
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
        return sd.InputStream(
            device=device_id, samplerate=samplerate, channels=channels
        )
