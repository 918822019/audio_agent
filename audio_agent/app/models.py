from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


DEFAULT_BACKEND_CANDIDATES = (
    "audio_agent.hardware.backends.sounddevice_backend.SoundDeviceBackend",
    "audio_agent.hardware.backends.coreaudio_backend.CoreAudioBackend",
    "audio_agent.hardware.backends.windows_backend.WindowsBackend",
)


@dataclass(slots=True)
class ApplicationSettings:
    auto_open_streams: bool = True
    capture_logs: bool = True
    log_buffer_size: int = 2000
    backend_candidates: tuple[str, ...] = DEFAULT_BACKEND_CANDIDATES


@dataclass(slots=True)
class ApplicationComponents:
    hardware: Any = None
    analysis: Any = None
    decision: Any = None
    capabilities: dict[str, Any] = field(default_factory=dict)
    action_notifier: Callable[[dict], Any] | None = None
