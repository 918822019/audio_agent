# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/backends/mock_backend.py
from typing import Any, Iterable, Optional
from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


# 类 `MockBackend`：自动注释模板，需补充详细说明（Google 风格）。
class MockBackend(AudioHardwareInterface):
    """简单的 Mock 后端，用于开发与单元测试。

    返回一些模拟设备信息，行为确定且不依赖任何系统库。
    """

    def __init__(self) -> None:
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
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
        """执行 `list_devices` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        for d in self._devices:
            yield AudioDeviceInfo(d)

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """获取default input。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return AudioDeviceInfo(self._devices[0])

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """获取default output。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return AudioDeviceInfo(self._devices[1])

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """获取device info。自动生成注释，请校验并补充。
        
        Args:
            device_id (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        for d in self._devices:
            if d["id"] == device_id:
                return AudioDeviceInfo(d)
        raise KeyError(f"device {device_id} not found")

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """执行 `supports_sample_rate` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            device_id (Any): 参数说明。
            rate (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        info = self.get_device_info(device_id)
        return abs(info.get("default_samplerate", 48000) - rate) <= 0.01 * rate

    def open_input_stream(self, device_id: Any, samplerate: float, channels: int):
        """执行 `open_input_stream` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            device_id (Any): 参数说明。
            samplerate (Any): 参数说明。
            channels (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        class DummyStream:
            """执行 `DummyStream` 相关逻辑。自动生成注释，请校验并补充。
            """
            def __enter__(self):
                """执行 `__enter__` 相关逻辑。自动生成注释，请校验并补充。
                
                Returns:
                    Any: 返回值说明。
                """
                return self

            def __exit__(self, exc_type, exc, tb):
                """执行 `__exit__` 相关逻辑。自动生成注释，请校验并补充。
                
                Args:
                    exc_type (Any): 参数说明。
                    exc (Any): 参数说明。
                    tb (Any): 参数说明。
                
                Returns:
                    Any: 返回值说明。
                """
                return False

            def read(self, frames: int):
                """执行 `read` 相关逻辑。自动生成注释，请校验并补充。
                
                Args:
                    frames (Any): 参数说明。
                
                Returns:
                    Any: 返回值说明。
                """
                import numpy as np

                return np.zeros((frames, channels), dtype="float32")

        return DummyStream()

    def set_default_input(self, device_id: Any) -> bool:
        """设置default input。自动生成注释，请校验并补充。
        
        Args:
            device_id (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        try:
            # validate device exists
            self.get_device_info(device_id)
            self._default_input_id = device_id
            return True
        except Exception:
            return False

    def set_default_output(self, device_id: Any) -> bool:
        """设置default output。自动生成注释，请校验并补充。
        
        Args:
            device_id (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        try:
            self.get_device_info(device_id)
            self._default_output_id = device_id
            return True
        except Exception:
            return False
