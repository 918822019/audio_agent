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
