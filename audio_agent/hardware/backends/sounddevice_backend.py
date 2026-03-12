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
        # 在初始化时可以选择自动扫描硬件并保存探测信息
        self.probe_info = self.probe_hardware()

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
        """尝试设置 sounddevice 的默认输入设备（best-effort）。"""
        try:
            cur_out = sd.default.device[1] if sd.default.device is not None else None
            sd.default.device = (device_id, cur_out)
            return True
        except Exception:
            return False

    def set_default_output(self, device_id: Any) -> bool:
        """尝试设置 sounddevice 的默认输出设备（best-effort）。"""
        try:
            cur_in = sd.default.device[0] if sd.default.device is not None else None
            sd.default.device = (cur_in, device_id)
            return True
        except Exception:
            return False
