# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/abstraction.py
"""硬件抽象层（HAL）接口定义。

该模块定义了上层组件与具体音频后台（CoreAudio、ALSA、sounddevice 等）之间的契约。
目的是：
- 将平台/后端差异隐藏在实现内部；
- 为上层（分析/决策/应用）提供一组稳定且可测试的操作。

实现注意事项：
- 所有实现应该保持轻量：返回简单可序列化的数据结构（例如 dict）以便于日志和测试；
- 关于流（stream）对象，建议返回实现自己的上下文管理器或原生 backend 的句柄；上层只需调用 ``open_input_stream(...)`` 并在完成后关闭/退出上下文即可；
- 避免在接口中引入特定第三方类型（例如 sounddevice.Stream），而使用通用类型（``Any`` 或自定义 wrapper）。
"""

from __future__ import annotations
from abc import ABC, abstractmethod
from typing import Any, Dict, Iterable, Optional


# 类 `AudioDeviceInfo`：自动注释模板，需补充详细说明（Google 风格）。
class AudioDeviceInfo(Dict[str, Any]):
    """轻量设备信息结构（dict 兼容）。

    建议包含字段（非强制）：
    - ``id``: 后端设备标识（可用于打开流）
    - ``name``: 设备可读名称
    - ``max_input_channels`` / ``max_output_channels``: 支持的通道数
    - ``default_samplerate``: 推荐采样率

    该类型继承自 ``dict``，方便将底层后端返回的字典直接返回给上层。
    """


# 类 `AudioHardwareInterface`：自动注释模板，需补充详细说明（Google 风格）。
class AudioHardwareInterface(ABC):
    """硬件抽象层接口。

    目标：为上层提供统一的设备查询与流控制接口，屏蔽不同平台差异。

    典型使用示例::

        hw: AudioHardwareInterface = CoreAudioBackend()
        for dev in hw.list_devices():
            print(dev.get('name'))

        default_in = hw.get_default_input()
        with hw.open_input_stream(default_in['id'], samplerate=48000, channels=1) as stream:
            data = stream.read(1024)

    注意：具体实现可以同步或异步地管理流，但接口保持同步函数签名以简化上层调用。
    """

    @abstractmethod
    def list_devices(self) -> Iterable[AudioDeviceInfo]:
        """列出可用音频设备。

        返回可迭代的 ``AudioDeviceInfo`` 项。上层不应依赖返回顺序。
        """

    @abstractmethod
    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """返回默认输入设备信息（如果有）。

        返回 ``None`` 表示当前环境没有默认输入设备（例如无麦克风）。
        """

    @abstractmethod
    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """返回默认输出设备信息（如果有）。

        与 ``get_default_input`` 类似。
        """

    @abstractmethod
    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """按设备标识返回设备信息对象。

        ``device_id`` 是后端特定的标识符（可能是整数索引或字符串）。
        如果找不到设备，应抛出合适的异常（例如 ``KeyError`` 或自定义异常）。
        """

    @abstractmethod
    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """检查指定采样率是否被支持。

        返回 ``True`` 表示该设备支持指定的采样率（或可以通过硬件/驱动以该速率运行）。
        上层可基于此结果决定是否需要做重采样。
        """

    def probe_hardware(self) -> Dict[str, Any]:
        """默认的硬件探测实现：返回 `list_devices()` 的结果和空的 `card_models` 列表。

        子类可以重写此方法以实现更复杂的探测（例如从驱动或系统 API 读取型号）。
        """
        devices = list(self.list_devices())
        return {"devices": devices, "card_models": []}

    @abstractmethod
    def open_input_stream(self, device_id: Any, samplerate: float, channels: int):
        """打开输入流的上下文管理器（可选）。

        推荐实现返回一个上下文管理器，使上层可以按如下方式使用::

            with hw.open_input_stream(device_id, 48000, 1) as stream:
                frames = stream.read(1024)

        如果后端不支持某些参数，应当在此抛出异常以便上层处理。
        返回值的具体 API 由实现定义，但文档中应说明可用的方法（例如 ``read(count)``、``start()``、``stop()`` 等）。
        """

    @abstractmethod
    def set_default_input(self, device_id: Any) -> bool:
        """设置系统或会话的默认输入设备（best-effort）。

        返回 True 表示操作成功，False 表示不可用或失败。
        实现可以选择对系统范围（例如 CoreAudio 系统属性）或运行时会话（例如 AVAudioSession）进行修改。
        """

    @abstractmethod
    def set_default_output(self, device_id: Any) -> bool:
        """设置系统或会话的默认输出设备（best-effort）。

        返回 True 表示操作成功，False 表示不可用或失败。
        """
