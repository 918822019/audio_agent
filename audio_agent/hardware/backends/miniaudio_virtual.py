from typing import Any, Iterable, Optional
from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


class MiniaudioVirtualBackend(AudioHardwareInterface):
    """基于 Miniaudio 的“虚拟声卡”后端（轻量实现）。

    说明：该实现提供一个可用于开发和 CI 的“虚拟”输入/输出设备，
    行为可预测且独立于系统硬件。若运行环境安装了 `miniaudio`，
    可以在将来扩展为通过 miniaudio 打开真实/虚拟流。
    """

    def __init__(self) -> None:
        self._devices = [
            {
                "id": "miniaudio_virtual_in_0",
                "name": "Miniaudio Virtual Input",
                "max_input_channels": 2,
                "default_samplerate": 48000,
            },
            {
                "id": "miniaudio_virtual_out_0",
                "name": "Miniaudio Virtual Output",
                "max_output_channels": 2,
                "default_samplerate": 48000,
            },
        ]
        self._default_input_id = self._devices[0]["id"]
        self._default_output_id = self._devices[1]["id"]

    def list_devices(self) -> Iterable[AudioDeviceInfo]:
        for d in self._devices:
            yield AudioDeviceInfo(d)

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        return AudioDeviceInfo(self._devices[0])

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        return AudioDeviceInfo(self._devices[1])

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        for d in self._devices:
            if d["id"] == device_id:
                return AudioDeviceInfo(d)
        raise KeyError(f"device {device_id} not found")

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        info = self.get_device_info(device_id)
        return abs(info.get("default_samplerate", 48000) - rate) <= 0.01 * rate

    def open_input_stream(self, device_id: Any, samplerate: float, channels: int):
        class VirtualStream:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, frames: int):
                try:
                    import numpy as np

                    return np.zeros((frames, channels), dtype="float32")
                except Exception:
                    # 回退：返回 Python 列表
                    return [[0.0] * channels for _ in range(frames)]

        return VirtualStream()

    def set_default_input(self, device_id: Any) -> bool:
        try:
            self.get_device_info(device_id)
            self._default_input_id = device_id
            return True
        except Exception:
            return False

    def set_default_output(self, device_id: Any) -> bool:
        try:
            self.get_device_info(device_id)
            self._default_output_id = device_id
            return True
        except Exception:
            return False
