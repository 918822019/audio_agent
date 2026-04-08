# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：tests/conftest.py
import sys
import io
import wave
from pathlib import Path

import numpy as np
import pytest

# 将项目根目录加入 sys.path，确保 tests/ 下用例可导入 package `audio_agent`
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


# 函数 `make_test_wav_bytes`：自动注释模板，需补充详细说明（Google 风格）。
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


# 函数 `_auto_markers_for_path`：自动注释模板，需补充详细说明（Google 风格）。
def _auto_markers_for_path(path_str: str) -> set[str]:
    p = path_str.lower().replace("\\", "/")
    marks = set()

    # 维度一：测试层级（先按目录，再按文件名）
    if "/tests/contract/" in p:
        marks.add("contract")
    elif "/tests/integration/" in p:
        marks.add("integration")
    elif "/tests/unit/" in p:
        marks.add("unit")
    elif "contract" in p or "snapshot" in p:
        marks.add("contract")
    elif "integration" in p or "_smoke" in p or "ws_" in p:
        marks.add("integration")
    else:
        marks.add("unit")

    # 维度二：领域标签
    if "/tests/api/" in p or "test_api_" in p or "/api/" in p or "server" in p or "ws_" in p:
        marks.add("api")
    if "/tests/decision/" in p or "decision" in p:
        marks.add("decision")
    if "/tests/tune/" in p or "audio_tune" in p or "tune_" in p:
        marks.add("tune")
    if "/tests/hardware/" in p or "hardware" in p or "backend" in p or "mic_" in p:
        marks.add("hardware")
    if "events" in p:
        marks.add("events")
    if "style_" in p:
        marks.add("style")

    return marks


# 函数 `pytest_collection_modifyitems`：自动注释模板，需补充详细说明（Google 风格）。
def pytest_collection_modifyitems(config, items):
    for item in items:
        p = str(item.fspath)
        for m in _auto_markers_for_path(p):
            item.add_marker(getattr(pytest.mark, m))
