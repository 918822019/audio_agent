from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any, Dict, Iterable, Optional


class AudioDeviceInfo(Dict[str, Any]):
    """轻量设备信息结构（dict 兼容）。"""


class AudioHardwareInterface(ABC):
    """硬件抽象层接口。

    目标：为上层提供统一的查询与流控制接口，屏蔽不同平台差异。
    """

    @abstractmethod
    def list_devices(self) -> Iterable[AudioDeviceInfo]:
        """列出可用音频设备。"""

    @abstractmethod
    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """返回默认输入设备信息（如果有）。"""

    @abstractmethod
    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """返回默认输出设备信息（如果有）。"""

    @abstractmethod
    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """按设备标识返回设备信息对象。"""

    @abstractmethod
    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """检查指定采样率是否被支持。"""

    @abstractmethod
    def open_input_stream(self, device_id: Any, samplerate: float, channels: int):
        """打开输入流的上下文管理器（可选）。返回对象/handle，或抛异常。"""
