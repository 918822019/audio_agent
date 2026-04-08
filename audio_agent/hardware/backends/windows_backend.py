# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/backends/windows_backend.py
"""Windows 音频后端：优先使用 `sounddevice`（PortAudio/WASAPI），作为 WASAPI/ASIO 的实用回退实现。

实现要点：
- 若可用，优先选择 hostapi 名称中包含 "WASAPI" 的 hostapi（Windows 上通常为低延迟路径）。
- 提供与抽象层兼容的接口；不依赖系统特权。
"""

from typing import Any, Iterable, Optional

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - 可选依赖
    sd = None

from ..abstraction import AudioHardwareInterface, AudioDeviceInfo

try:
    from . import _windows_util as _windows_util
except Exception:
    _windows_util = None


    def __init__(self, preferred_hostapi: Optional[str] = "WASAPI") -> None:
    """执行 `WindowsBackend` 相关逻辑。自动生成注释，请校验并补充。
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
        # 自动探测并缓存硬件摘要
        try:
            self.probe_info = self.probe_hardware()
        except Exception:
            self.probe_info = {"devices": [], "card_models": []}

    def probe_hardware(self) -> dict:
        """扫描并返回设备与声卡/hostapi 型号信息。

        返回字典包含 'devices'（AudioDeviceInfo 列表）和 'card_models'（字符串列表）。
        """
        devices = list(self.list_devices())
        card_models = []
        try:
            hostapis = {i: h.get("name") for i, h in enumerate(sd.hostapis())}
        except Exception:
            hostapis = {}

        # 1) 优先尝试用 PowerShell 获取系统级声卡信息（仅在 Windows 上）
        import sys, subprocess, json as _json

        if sys.platform == "win32":
            try:
                ps = "Get-CimInstance Win32_SoundDevice | Select-Object Name,Manufacturer | ConvertTo-Json"
                completed = subprocess.run(
                    [
                        "powershell",
                        "-NoProfile",
                        "-Command",
                        ps,
                    ],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                j = _json.loads(completed.stdout)
                names = set()
                if isinstance(j, list):
                    for item in j:
                        n = item.get("Name")
                        m = item.get("Manufacturer")
                        if n:
                            names.add(f"{n} ({m})" if m else n)
                elif isinstance(j, dict):
                    n = j.get("Name")
                    m = j.get("Manufacturer")
                    if n:
                        names.add(f"{n} ({m})" if m else n)
                for nm in names:
                    if nm not in card_models:
                        card_models.append(nm)
            except Exception:
                pass

        # 2) 回退：使用 sounddevice 提取 hostapi 信息
        for d in devices:
            name = d.get("name") or str(d.get("index", "unknown"))
            hostapi = d.get("hostapi")
            hostname = hostapis.get(hostapi) if hostapi is not None else None
            model = name if hostname is None else f"{name} ({hostname})"
            if model not in card_models:
                card_models.append(model)

        # 优先将首选 hostapi 放到前面（如果存在）
        if self._hostapi_id is not None:
            pref = hostapis.get(self._hostapi_id)
            if pref and pref not in card_models:
                card_models.insert(0, pref)

        return {"devices": devices, "card_models": card_models}

    def get_card_models(self) -> list:
        """获取card models。自动生成注释，请校验并补充。
        
        Returns:
            Any: 返回值说明。
        """
        return list(getattr(self, "probe_info", {}).get("card_models", []))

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
        """返回 Windows 上 sounddevice/PortAudio 报告的设备列表。"""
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
        """若设备支持 ``rate``（输入或输出）则返回 True。

        封装 sounddevice 的输入/输出检查，仅在两者都失败时返回 False。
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

        若初始化时选中了首选 hostapi（例如 WASAPI），会在此优先应用。
        """
        kwargs = dict(device=device_id, samplerate=samplerate, channels=channels)
        if self._hostapi_id is not None:
            kwargs["hostapi"] = self._hostapi_id
        return sd.InputStream(**kwargs)

    def set_default_input(self, device_id: Any) -> bool:
        """尝试设置默认输入设备。支持 sd: 风格 id 或设备名称/ID。"""
        if _windows_util is None:
            return False
        # 若为 sd 风格 id，尝试映射为可读设备名
        if (
            isinstance(device_id, str)
            and device_id.startswith("sd:")
            and sd is not None
        ):
            try:
                parts = device_id.split(":", 2)
                idx = int(parts[1])
                dev = sd.query_devices(idx)
                name = dev.get("name")
                return _windows_util.set_default_device(name or device_id, mode="input")
            except Exception:
                return _windows_util.set_default_device(device_id, mode="input")
        return _windows_util.set_default_device(device_id, mode="input")

    def set_default_output(self, device_id: Any) -> bool:
        """尝试设置默认输出设备。支持 sd: 风格 id 或设备名称/ID。"""
        if _windows_util is None:
            return False
        if (
            isinstance(device_id, str)
            and device_id.startswith("sd:")
            and sd is not None
        ):
            try:
                parts = device_id.split(":", 2)
                idx = int(parts[1])
                dev = sd.query_devices(idx)
                name = dev.get("name")
                return _windows_util.set_default_device(
                    name or device_id, mode="output"
                )
            except Exception:
                return _windows_util.set_default_device(device_id, mode="output")
        return _windows_util.set_default_device(device_id, mode="output")
