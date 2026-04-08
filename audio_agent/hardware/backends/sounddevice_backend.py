# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/backends/sounddevice_backend.py
"""使用 `sounddevice` 提供的真实设备绑定（可跨平台）。

这是一个轻量包装，供在支持 sounddevice 的环境下直接使用。
"""

from typing import Any, Iterable, Optional

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - 可选依赖
    sd = None

from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


    def __init__(self) -> None:
    """执行 `SoundDeviceBackend` 相关逻辑。自动生成注释，请校验并补充。
    """
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Returns:
            None: 无返回值。
        """
        if sd is None:
            raise RuntimeError("未检测到 sounddevice，请先执行 pip install sounddevice")
        # 在初始化时可以选择自动扫描硬件并保存探测信息
        self.probe_info = self.probe_hardware()

    def list_devices(self) -> Iterable[AudioDeviceInfo]:
        """以 ``AudioDeviceInfo`` 字典形式返回可用设备。

        该生成器会为每个设备返回轻量字典，调用方无需直接依赖 sounddevice
        即可读取 ``name``、``max_input_channels``、``default_samplerate`` 等字段。
        """
        for d in sd.query_devices():
            yield AudioDeviceInfo(d)

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """返回默认输入设备信息；不可用时返回 ``None``。"""
        idx = sd.default.device[0]
        if idx is None:
            return None
        return AudioDeviceInfo(sd.query_devices(idx))

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """返回默认输出设备信息；不可用时返回 ``None``。"""
        idx = sd.default.device[1]
        if idx is None:
            return None
        return AudioDeviceInfo(sd.query_devices(idx))

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """返回 ``device_id`` 对应设备信息（委托给 sounddevice）。"""
        return AudioDeviceInfo(sd.query_devices(device_id))

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """若设备很可能支持 ``rate``（输入或输出），返回 True。

        内部使用 sounddevice 的检查方法，仅当输入与输出检查均失败时才返回 False。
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
        """按给定参数返回 sounddevice ``InputStream``。

        调用方可将返回对象作为上下文管理器使用::

            with backend.open_input_stream(id, 48000, 1) as s:
                frames = s.read(1024)
        """
        return sd.InputStream(
            device=device_id, samplerate=samplerate, channels=channels
        )

    def probe_hardware(self) -> dict:
        """扫描可用设备并尝试提取声卡/驱动型号信息。

        返回示例结构::
            {
                'devices': [AudioDeviceInfo, ...],
                'card_models': ['Built-in Microphone', 'Focusrite USB Audio', ...]
            }

        实现为启发式提取：优先使用设备名称与 hostapi 名称组合。
        """
        devices = list(self.list_devices())
        card_models = []
        try:
            hostapis = {i: h for i, h in enumerate(sd.query_hostapis())}
        except Exception:
            hostapis = {}

        for d in devices:
            name = d.get("name") or d.get("device") or "unknown"
            # sounddevice 设备信息中可能包含 hostapi 字段
            hostapi_idx = d.get("hostapi")
            hostapi_name = None
            if hostapi_idx is not None and hostapi_idx in hostapis:
                hostapi_name = hostapis[hostapi_idx].get("name")
            model = name if hostapi_name is None else f"{name} ({hostapi_name})"
            if model not in card_models:
                card_models.append(model)

        return {"devices": devices, "card_models": card_models}

    def get_card_models(self) -> list:
        """返回最近一次探测得到的声卡型号列表（字符串）。"""
        return list(self.probe_info.get("card_models", []))

    def set_default_input(self, device_id: Any) -> bool:
        """尝试设置 sounddevice 默认输入设备（尽力而为）。"""
        try:
            cur_out = sd.default.device[1] if sd.default.device is not None else None
            sd.default.device = (device_id, cur_out)
            return True
        except Exception:
            return False

    def set_default_output(self, device_id: Any) -> bool:
        """尝试设置 sounddevice 默认输出设备（尽力而为）。"""
        try:
            cur_in = sd.default.device[0] if sd.default.device is not None else None
            sd.default.device = (cur_in, device_id)
            return True
        except Exception:
            return False
