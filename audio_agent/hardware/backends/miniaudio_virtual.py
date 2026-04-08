# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/backends/miniaudio_virtual.py
from typing import Any, Iterable, Optional
from ..abstraction import AudioHardwareInterface, AudioDeviceInfo


# 类 `MiniaudioVirtualBackend`：自动注释模板，需补充详细说明（Google 风格）。
class MiniaudioVirtualBackend(AudioHardwareInterface):
    """可生成测试信号的虚拟声卡后端。

    参数化选项（在实例化时设置）：
    - waveform: 'sine' | 'noise' | 'sweep'
    - amplitude: 线性幅值（0..1），例如 0.1 ~ -20 dBFS
    - freq: 基频（Hz），对 `sine` 有效
    - sweep_end: `sweep` 终止频率（Hz）

    open_input_stream 接口会返回一个上下文管理器，该管理器的 `read(frames)`
    返回形状为 (frames, channels) 的 float32 numpy 数组（或回退为列表）。
    """

    def __init__(
        self,
        waveform: str = "sine",
        amplitude: float = 0.1,
        freq: float = 1000.0,
        sweep_end: float = 8000.0,
    ) -> None:
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            waveform (Any): 参数说明。
            amplitude (Any): 参数说明。
            freq (Any): 参数说明。
            sweep_end (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.waveform = waveform
        self.amplitude = float(amplitude)
        self.freq = float(freq)
        self.sweep_end = float(sweep_end)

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
        """返回一个可读取测试信号的上下文管理器。"""

        class VirtualStream:
            """执行 `VirtualStream` 相关逻辑。自动生成注释，请校验并补充。
            """
            def __init__(self, parent: "MiniaudioVirtualBackend"):
                """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
                
                Args:
                    parent (Any): 参数说明。
                
                Returns:
                    None: 无返回值。
                """
                self.parent = parent
                self.samplerate = None
                self.channels = None
                self._pos = 0.0  # 以秒为单位的时间位置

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
                try:
                    import numpy as np

                    sr = float(self.samplerate)
                    t0 = self._pos
                    t = t0 + (np.arange(frames) / sr)
                    wf = self.parent.waveform
                    amp = float(self.parent.amplitude)
                    if wf == "sine":
                        sig = amp * np.sin(2.0 * np.pi * self.parent.freq * t)
                    elif wf == "noise":
                        sig = amp * np.random.normal(0.0, 1.0, size=frames)
                    elif wf == "sweep":
                        # 线性扫频从 freq -> sweep_end，基于时间位置
                        f0 = float(self.parent.freq)
                        f1 = float(self.parent.sweep_end)
                        # 假设每次 read 的片段延续扫频，使用瞬时相位积分
                        duration = frames / sr
                        # 生成时间 vector 相对 t0
                        tt = t
                        # 线性频率随时间变化
                        k = (f1 - f0) / max(1.0, duration)
                        # 简化实现：使用累加相位近似
                        phase = (
                            2.0 * np.pi * (f0 * tt + 0.5 * (f1 - f0) * (tt - t0) * tt)
                        )
                        sig = amp * np.sin(phase)
                    else:
                        sig = np.zeros(frames, dtype="float32")

                    self._pos += frames / sr
                    # 多通道处理：复制到每个通道
                    if channels > 1:
                        out = np.tile(sig.reshape(frames, 1), (1, channels)).astype(
                            "float32"
                        )
                    else:
                        out = sig.astype("float32").reshape(frames, 1)
                    return out
                except Exception:
                    # 回退：返回列表形式的零（safe fallback）
                    return [[0.0] * channels for _ in range(frames)]

        vs = VirtualStream(self)
        vs.samplerate = samplerate
        vs.channels = channels
        return vs

    def set_default_input(self, device_id: Any) -> bool:
        """设置default input。自动生成注释，请校验并补充。
        
        Args:
            device_id (Any): 参数说明。
        
        Returns:
            Any: 返回值说明。
        """
        try:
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
