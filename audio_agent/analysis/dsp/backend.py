# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/analysis/dsp/backend.py
from __future__ import annotations

from importlib import import_module


try:
    pedalboard = import_module("pedalboard")
    Compressor = pedalboard.Compressor
    EQ = pedalboard.EQ
    Limiter = pedalboard.Limiter
    Reverb = pedalboard.Reverb
except ImportError:
    Compressor = EQ = Limiter = Reverb = None


__all__ = ["Compressor", "EQ", "Reverb", "Limiter"]
