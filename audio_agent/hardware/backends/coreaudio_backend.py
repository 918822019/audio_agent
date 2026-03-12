"""macOS Core Audio 后端（优先使用 pyobjc 的 AVFoundation 枚举输入设备，
在需要打开流时会尽可能使用 sounddevice）。

说明：该后端为折衷实现：
- 如果安装了 `pyobjc`（提供 `AVFoundation`），会优先用它列出输入设备。
- 若安装了 `sounddevice`，会使用它来打开输入流与查询输出设备/采样率支持。
"""

from typing import Any, Iterable, Optional

try:
    import AVFoundation
except Exception:  # pragma: no cover - optional dep
    AVFoundation = None

try:
    import sounddevice as sd
except Exception:  # pragma: no cover - optional dep
    sd = None

from ..abstraction import AudioHardwareInterface, AudioDeviceInfo

import threading
import queue
import time
import ctypes
import traceback

try:
    import numpy as np
except Exception:
    np = None


class CoreAudioBackend(AudioHardwareInterface):
    def __init__(self) -> None:
        if AVFoundation is None and sd is None:
            raise RuntimeError(
                "需要安装 pyobjc（AVFoundation）或 sounddevice 以使用 CoreAudioBackend"
            )

    def list_devices(self) -> Iterable[AudioDeviceInfo]:
        """Yield available devices discovered via AVFoundation and sounddevice.

        AVFoundation is used to enumerate input devices (macOS only). If
        ``sounddevice`` is available, its device list is merged as a fallback
        and to provide output devices.
        """
        seen = set()
        # AVFoundation inputs
        if AVFoundation is not None:
            try:
                for d in AVFoundation.AVCaptureDevice.devicesWithMediaType_(
                    AVFoundation.AVMediaTypeAudio
                ):
                    uid = str(d.uniqueID())
                    name = str(d.localizedName())
                    info = {"id": uid, "name": name, "type": "input"}
                    seen.add(uid)
                    yield AudioDeviceInfo(info)
            except Exception:
                # best-effort: 忽略不可预期的 pyobjc 错误
                pass

        # sounddevice 全部设备（可能包含输出）
        if sd is not None:
            try:
                for idx, d in enumerate(sd.query_devices()):
                    dev = dict(d)
                    # 使用组合 id 保持唯一性
                    sd_id = f"sd:{idx}:{dev.get('name') }"
                    if sd_id in seen:
                        continue
                    dev["id"] = sd_id
                    dev["sd_index"] = idx
                    yield AudioDeviceInfo(dev)
            except Exception:
                pass

    def get_default_input(self) -> Optional[AudioDeviceInfo]:
        """Return the default input device info, preferring sounddevice.

        Falls back to AVFoundation when sounddevice is unavailable.
        """
        if sd is not None:
            try:
                idx = sd.default.device[0]
                if idx is not None:
                    return AudioDeviceInfo(sd.query_devices(idx))
            except Exception:
                pass

        if AVFoundation is not None:
            try:
                d = AVFoundation.AVCaptureDevice.defaultDeviceWithMediaType_(
                    AVFoundation.AVMediaTypeAudio
                )
                if d is not None:
                    return AudioDeviceInfo(
                        {
                            "id": str(d.uniqueID()),
                            "name": str(d.localizedName()),
                            "type": "input",
                        }
                    )
            except Exception:
                pass

        return None

    def get_default_output(self) -> Optional[AudioDeviceInfo]:
        """Return the default output device info when available.

        AVFoundation does not provide a generic output enumeration, so this
        method delegates to sounddevice when present.
        """
        if sd is not None:
            try:
                idx = sd.default.device[1]
                if idx is not None:
                    return AudioDeviceInfo(sd.query_devices(idx))
            except Exception:
                pass
        # AVFoundation 不提供输出枚举的通用接口，这里返回 None
        return None

    def get_device_info(self, device_id: Any) -> AudioDeviceInfo:
        """Resolve ``device_id`` to an ``AudioDeviceInfo``.

        Accepts both sounddevice-style ids (``sd:<index>:<name>``) and
        AVFoundation uniqueIDs. Raises ``KeyError`` if not found.
        """
        # 尝试以 sd_index 查找
        if (
            isinstance(device_id, str)
            and device_id.startswith("sd:")
            and sd is not None
        ):
            try:
                parts = device_id.split(":")
                idx = int(parts[1])
                return AudioDeviceInfo(sd.query_devices(idx))
            except Exception:
                pass

        # 尝试匹配 AVFoundation uniqueID
        if AVFoundation is not None:
            try:
                for d in AVFoundation.AVCaptureDevice.devicesWithMediaType_(
                    AVFoundation.AVMediaTypeAudio
                ):
                    if str(d.uniqueID()) == str(device_id):
                        return AudioDeviceInfo(
                            {
                                "id": str(d.uniqueID()),
                                "name": str(d.localizedName()),
                                "type": "input",
                            }
                        )
            except Exception:
                pass

        raise KeyError(f"device {device_id} not found")

    def supports_sample_rate(self, device_id: Any, rate: float) -> bool:
        """Check whether the device likely supports ``rate``.

        Delegates to sounddevice checks when available; otherwise returns
        True to avoid overly conservative failures.
        """
        if sd is not None:
            try:
                sd.check_input_settings(
                    device=device_id if not isinstance(device_id, str) else None,
                    samplerate=rate,
                )
                return True
            except Exception:
                try:
                    sd.check_output_settings(
                        device=device_id if not isinstance(device_id, str) else None,
                        samplerate=rate,
                    )
                    return True
                except Exception:
                    return False
        # 无法验证时假定支持（保守决策交给上层）
        return True

    def open_input_stream(self, device_id: Any, samplerate: float, channels: int):
        """Open an input stream, preferring sounddevice but falling back to
        AVAudioEngine when only pyobjc is available.
        """
        # 优先使用 sounddevice（若可用），否则尝试使用 AVAudioEngine
        if sd is not None:
            # 如果 device_id 是 sd 风格 id，转换为索引
            if isinstance(device_id, str) and device_id.startswith("sd:"):
                try:
                    idx = int(device_id.split(":")[1])
                    return sd.InputStream(
                        device=idx, samplerate=samplerate, channels=channels
                    )
                except Exception:
                    pass
            # 直接尝试用 device_id（可能是整数索引或 None）
            return sd.InputStream(
                device=device_id, samplerate=samplerate, channels=channels
            )

        # 使用 AVAudioEngine 实现输入流（需要 pyobjc）
        if AVFoundation is not None:
            return AVAudioEngineInputStream(samplerate=samplerate, channels=channels)

        raise RuntimeError(
            "无法打开流：sounddevice 未安装，且 pyobjc/AVFoundation 不可用"
        )


class AVAudioEngineInputStream:
    """基于 AVAudioEngine 的输入流包装。

    提供一个上下文管理器和 `read(frames)` 方法，返回 numpy 数组或原始缓冲。

    说明：依赖 pyobjc 的 AVFoundation；若未安装 `numpy`，`read` 将返回原始 Python 列表。
    """

    def __init__(
        self,
        samplerate: float = 48000.0,
        channels: int = 1,
        buffer_size: int = 1024,
        device_id: Optional[str] = None,
    ):
        if AVFoundation is None:
            raise RuntimeError(
                "AVFoundation (pyobjc) 未安装，无法使用 AVAudioEngineInputStream"
            )
        self.sr = float(samplerate)
        self.channels = int(channels)
        self.buffer_size = int(buffer_size)
        self.device_id = device_id
        self._engine = AVFoundation.AVAudioEngine.alloc().init()
        self._input_node = self._engine.inputNode()
        self._queue = queue.Queue()
        self._running = False
        self._lock = threading.Lock()

    def _tap_block(self, buffer, when):
        """Callback invoked by AVAudioEngine: convert AVAudioPCMBuffer to numpy.

        This method attempts multiple strategies (ctypes, memoryview) to
        extract interleaved float data and enqueue it for ``read()``.
        It must never raise to avoid disrupting the audio thread.
        """
        try:
            frame_len = int(buffer.frameLength())
            ch = int(buffer.format().channelCount())
            data = None
            if hasattr(buffer, "floatChannelData") and np is not None:
                try:
                    ptr = buffer.floatChannelData()
                    # 尝试用 ctypes 将指针转换为可用的 float 数组
                    c_ptr = ctypes.cast(
                        ptr, ctypes.POINTER(ctypes.POINTER(ctypes.c_float))
                    )
                    arr = []
                    for c_idx in range(ch):
                        try:
                            channel_ptr = c_ptr[c_idx]
                            np_arr = np.ctypeslib.as_array(
                                channel_ptr, shape=(frame_len,)
                            )
                            # 复制以确保数据在 Python 可用范围内
                            arr.append(np_arr.copy())
                        except Exception:
                            # 单通道读取失败时回退到 zeros
                            arr.append(np.zeros((frame_len,), dtype=np.float32))
                    data = np.stack(arr, axis=1)
                except Exception:
                    # 如果 ctypes 路径失败，再尝试 memoryview 路径（某些 pyobjc 版本）
                    try:
                        ptr = buffer.floatChannelData()
                        arr = []
                        for c in range(ch):
                            buf_ptr = ptr[c]
                            mv = memoryview(buf_ptr)
                            arr.append(
                                np.frombuffer(mv, dtype=np.float32, count=frame_len)
                            )
                        data = np.stack(arr, axis=1)
                    except Exception:
                        data = None
            else:
                # 回退到零填充
                data = (
                    np.zeros((frame_len, ch), dtype=np.float32)
                    if np is not None
                    else [[0.0] * ch] * frame_len
                )

            # 非阻塞地放入队列
            try:
                self._queue.put_nowait(data)
            except Exception:
                # 若队列已满则丢弃以免阻塞音频线程
                pass
            # 轻量调试日志：记录每次 tap 的帧长度和通道数
            try:
                log_path = "/tmp/coreaudio_tap.log"
                with open(log_path, "a") as _f:
                    _f.write(
                        f"{time.time()} frames={frame_len} ch={ch} data_ok={data is not None}\n"
                    )
            except Exception:
                pass
        except Exception:
            # 记录异常到日志以便离线排查，但不要抛出（避免阻塞音频线程）
            try:
                log_path = "/tmp/coreaudio_tap.log"
                with open(log_path, "a") as _f:
                    _f.write(f"{time.time()} tap_exception:\n")
                    _f.write(traceback.format_exc())
                    _f.write("\n---\n")
            except Exception:
                pass
            return

    def __enter__(self):
        fmt = self._input_node.inputFormatForBus_(0)
        # 按需安装 tap
        # 注意：pyobjc block 回调使用 Python callable 即可
        # 先记录尝试信息
        try:
            with open("/tmp/coreaudio_tap.log", "a") as _f:
                _f.write(
                    f"{time.time()} install_tap try buffer_size={self.buffer_size}\n"
                )
        except Exception:
            pass

        try:
            # 如果指定了 device_id，尝试将其设置为偏好输入（best-effort）
            if self.device_id is not None:
                try:
                    session = getattr(AVFoundation, "AVAudioSession", None)
                    if session is not None:
                        shared = session.sharedInstance()
                        # 尝试通过 AVCaptureDevice 查找到匹配的设备并设置为 preferred input
                        try:
                            found = None
                            for d in AVFoundation.AVCaptureDevice.devicesWithMediaType_(
                                AVFoundation.AVMediaTypeAudio
                            ):
                                if str(d.uniqueID()) == str(self.device_id):
                                    found = d
                                    break
                            if found is not None:
                                # 尝试调用 setPreferredInput_error_（pyobjc 风格）
                                try:
                                    shared.setPreferredInput_error_(found, None)
                                except Exception:
                                    try:
                                        shared.setPreferredInput_(found)
                                    except Exception:
                                        pass
                        except Exception:
                            pass
                except Exception:
                    pass

            self._input_node.installTapOnBus_bufferSize_format_block_(
                0, self.buffer_size, fmt, self._tap_block
            )
        except Exception:
            # 安装 tap 失败时记录并继续尝试启动引擎（以便上层可降级）
            try:
                with open("/tmp/coreaudio_tap.log", "a") as _f:
                    _f.write(f"{time.time()} install_tap_failed:\n")
                    _f.write(traceback.format_exc())
            except Exception:
                pass

        # 启动引擎；如果首次启动失败则重试几次（best-effort）
        err = None
        attempts = 3
        for i in range(attempts):
            try:
                self._engine.prepare()
                # 有些 pyobjc 版本使用 startAndReturnError_，有些使用 startAndReturnError_ 接受 None
                try:
                    self._engine.startAndReturnError_(None)
                except Exception:
                    # 退回到 start() 方法
                    try:
                        self._engine.start()
                    except Exception:
                        raise
                self._running = True
                try:
                    with open("/tmp/coreaudio_tap.log", "a") as _f:
                        _f.write(
                            f"{time.time()} engine_started attempt={i+1} sampleRate={fmt.sampleRate()} channels={fmt.channelCount()}\n"
                        )
                except Exception:
                    pass
                # 给 tap 一点时间把首批数据推入队列
                time.sleep(0.05)
                err = None
                break
            except Exception as e:
                err = e
                try:
                    with open("/tmp/coreaudio_tap.log", "a") as _f:
                        _f.write(f"{time.time()} engine_start_attempt_failed {i+1}:\n")
                        _f.write(traceback.format_exc())
                except Exception:
                    pass
                time.sleep(0.05)
        if err:
            try:
                with open("/tmp/coreaudio_tap.log", "a") as _f:
                    _f.write(f"{time.time()} engine_start_failed:\n")
                    _f.write(traceback.format_exc())
            except Exception:
                pass
            raise RuntimeError(f"启动 AVAudioEngine 失败: {err}")
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            self._input_node.removeTapOnBus_(0)
        except Exception:
            pass
        try:
            self._engine.stop()
        except Exception:
            pass
        self._running = False
        # 清空队列
        while not self._queue.empty():
            try:
                self._queue.get_nowait()
            except Exception:
                break

    def read(self, frames: int, timeout: Optional[float] = 1.0):
        """尝试读取指定帧数的数据。返回 numpy 数组 (frames, channels)。"""
        if not self._running:
            raise RuntimeError("stream not running; use as context manager")
        out_chunks = []
        got = 0
        while got < frames:
            try:
                chunk = self._queue.get(timeout=timeout)
            except queue.Empty:
                break
            if np is not None:
                out_chunks.append(chunk)
                got += chunk.shape[0]
            else:
                out_chunks.extend(chunk)
                got += len(chunk)

        if np is not None and out_chunks:
            data = np.concatenate(out_chunks, axis=0)
            if data.shape[0] > frames:
                return data[:frames]
            # pad if shorter
            if data.shape[0] < frames:
                pad = np.zeros(
                    (frames - data.shape[0], data.shape[1]), dtype=data.dtype
                )
                return np.concatenate([data, pad], axis=0)
            return data

        return None
