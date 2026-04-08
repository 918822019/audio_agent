# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/__init__.py
from .abstraction import AudioHardwareInterface
from .backends.mock_backend import MockBackend
from .backends.sounddevice_backend import SoundDeviceBackend
from .backends.coreaudio_backend import CoreAudioBackend
from .backends.miniaudio_virtual import MiniaudioVirtualBackend

__all__ = [
    "AudioHardwareInterface",
    "MockBackend",
    "SoundDeviceBackend",
    "CoreAudioBackend",
    "MiniaudioVirtualBackend",
]
