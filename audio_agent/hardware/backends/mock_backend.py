from typing import Any, Iterable, Optional
from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


class MockBackend(AudioHardwareInterface):
    """简单的 Mock 后端，用于开发与单元测试。

    返回一些模拟设备信息，行为确定且不依赖任何系统库。
    """

    def __init__(self) -> None:
        self._devices = [
            {
                "id": "mock_in_0",
                "name": "Mock Input 1",
                "max_input_channels": 2,
                "default_samplerate": 48000,
            },
            {
                "id": "mock_out_0",
                "name": "Mock Output 1",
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
        class DummyStream:
            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, frames: int):
                import numpy as np

                return np.zeros((frames, channels), dtype="float32")

        return DummyStream()

    def set_default_input(self, device_id: Any) -> bool:
        try:
            # validate device exists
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
