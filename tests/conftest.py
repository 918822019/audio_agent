import sys
import io
import wave
from pathlib import Path

import numpy as np

# 将项目根目录加入 sys.path，确保 tests/ 下用例可导入 package `audio_agent`
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def make_test_wav_bytes(
    samplerate: int = 16000,
    duration_sec: float = 0.1,
    freq_hz: float = 220.0,
    amplitude: float = 0.05,
) -> bytes:
    frames = int(samplerate * duration_sec)
    t = np.arange(frames, dtype=np.float64) / float(samplerate)
    signal = amplitude * np.sin(2.0 * np.pi * freq_hz * t)
    pcm = np.clip(signal * 32767.0, -32768, 32767).astype(np.int16)

    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(samplerate)
        wf.writeframes(pcm.tobytes())
    return buf.getvalue()
