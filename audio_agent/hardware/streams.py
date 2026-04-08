# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/streams.py
"""通用输入流与缓冲管理。

提供 `BufferedInputStream`：封装底层后端（优先使用 sounddevice 回调以获得低延迟），
在不支持回调的后端上使用后台读取线程（适用于 AVAudioEngineInputStream / Mock）。
"""

from typing import Callable, Optional, Any

try:
    import sounddevice as sd
except Exception:
    sd = None

try:
    import numpy as np
except Exception:
    np = None

import threading
import time


# 类 `BufferedInputStream`：自动注释模板，需补充详细说明（Google 风格）。
class BufferedInputStream:
    """统一的输入流管理器。

    参数:
      backend: 硬件后端实例（实现 AudioHardwareInterface）或 None（当使用 sounddevice 时可为 None）
      device_id: 后端设备标识或 sounddevice 索引
      samplerate, channels: 音频参数
      frames_per_buffer: 每次回调/读取帧数
      callback: 每次收到数据时调用，签名 callback(data: np.ndarray)
    """

    def __init__(
        self,
        backend: Any,
        device_id: Any,
        samplerate: float = 48000.0,
        channels: int = 1,
        frames_per_buffer: int = 1024,
        callback: Optional[Callable[[Any], None]] = None,
    ) -> None:
        """执行 `__init__` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            backend (Any): 参数说明。
            device_id (Any): 参数说明。
            samplerate (Any): 参数说明。
            channels (Any): 参数说明。
            frames_per_buffer (Any): 参数说明。
            callback (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        self.backend = backend
        self.device_id = device_id
        self.samplerate = samplerate
        self.channels = channels
        self.frames_per_buffer = int(frames_per_buffer)
        self.callback = callback

        self._thread = None
        self._stop_event = threading.Event()
        self._sd_stream = None

    def _sd_callback(self, indata, frames, timeinfo, status):
        """执行 `_sd_callback` 相关逻辑。自动生成注释，请校验并补充。
        
        Args:
            indata (Any): 参数说明。
            frames (Any): 参数说明。
            timeinfo (Any): 参数说明。
            status (Any): 参数说明。
        
        Returns:
            None: 无返回值。
        """
        if self.callback is None:
            return
        if np is not None:
            self.callback(indata.copy())
        else:
            self.callback(indata.tolist())

    def start(self):
        """启动数据流并在回调中交付数据。

        优先使用 sounddevice 的回调模式以降低延迟；否则使用后端的流并在后台线程中读取。
        """
        self._stop_event.clear()

        if sd is not None:
            # 解析 device_id
            dev = None
            if isinstance(self.device_id, str) and self.device_id.startswith("sd:"):
                try:
                    dev = int(self.device_id.split(":")[1])
                except Exception:
                    dev = None
            elif isinstance(self.device_id, int):
                dev = self.device_id

            self._sd_stream = sd.InputStream(
                device=dev,
                samplerate=self.samplerate,
                channels=self.channels,
                blocksize=self.frames_per_buffer,
                callback=self._sd_callback,
            )
            self._sd_stream.start()
            return

        # 回退方案：使用 backend.open_input_stream 并在后台线程读取
        stream = self.backend.open_input_stream(
            self.device_id, self.samplerate, self.channels
        )

        def run():
            """运行。自动生成注释，请校验并补充。
            
            Returns:
                None: 无返回值。
            """
            with stream:
                while not self._stop_event.is_set():
                    try:
                        data = stream.read(self.frames_per_buffer)
                    except Exception:
                        data = None
                    if data is None:
                        # 避免空转导致 CPU 忙等
                        time.sleep(0.01)
                        continue
                    if self.callback:
                        self.callback(data)

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()

    def stop(self):
        """停止数据流并清理资源。"""
        if self._sd_stream is not None:
            try:
                self._sd_stream.stop()
                self._sd_stream.close()
            except Exception:
                pass
            self._sd_stream = None

        if self._thread is not None:
            self._stop_event.set()
            self._thread.join(timeout=1.0)
            self._thread = None
