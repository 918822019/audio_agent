# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/backends/linux_backend.py
"""Linux 音频后端：优先使用 `sounddevice`（PortAudio/ALSA/JACK），作为 ALSA/JACK 的实用回退实现。"""

from typing import Any, Iterable, Optional

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - 可选依赖
    sd = None

from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


    def __init__(self, preferred_hostapi: Optional[str] = "ALSA") -> None:
    """执行 `LinuxBackend` 相关逻辑。自动生成注释，请校验并补充。
    """
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            preferred_hostapi (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        if sd is None:
            raise RuntimeError("未检测到 sounddevice，请先执行 pip install sounddevice")
        self._preferred_hostapi = preferred_hostapi
        self._hostapi_id = self._select_hostapi(preferred_hostapi)

    def _select_hostapi(self, name_substring: Optional[str]) -> Optional[int]:
        """执行 `_select_hostapi` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            name_substring (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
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
        """返回 sounddevice/PortAudio 报告的设备列表。"""
        for d in sd.query_devices():
            yield AudioDeviceInfo(d)

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """返回默认输入设备信息；失败时返回 ``None``。"""
        try:
            idx = sd.default.device[0]
            if idx is None:
                return None
            return AudioDeviceInfo(sd.query_devices(idx))
        except Exception:
            return None

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """返回默认输出设备信息；失败时返回 ``None``。"""
        try:
            idx = sd.default.device[1]
            if idx is None:
                return None
            return AudioDeviceInfo(sd.query_devices(idx))
        except Exception:
            return None

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """返回 ``device_id`` 对应设备信息（委托给 sounddevice）。"""
        return AudioDeviceInfo(sd.query_devices(device_id))

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """若设备很可能能在 ``rate`` 下工作则返回 True。

        使用 sounddevice 输入/输出检查；仅当两者均抛异常时返回 False。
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
        """返回按 hostapi 配置的 sounddevice ``InputStream``。

        若初始化阶段选择了首选 host API，会通过 ``hostapi`` 参数传入。
        """
        kwargs = dict(device=device_id, samplerate=samplerate, channels=channels)
        if self._hostapi_id is not None:
            kwargs["hostapi"] = self._hostapi_id
        return sd.InputStream(**kwargs)
