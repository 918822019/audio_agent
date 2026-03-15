import numpy as np
import pytest

from audio_agent.hardware.backends.miniaudio_virtual import MiniaudioVirtualBackend
from audio_agent.analysis.dynamics import rms_db


def test_miniaudio_virtual_signal_levels():
    # Test sine wave generation: amplitude 0.1 -> RMS ~= 0.1/sqrt(2)
    mb = MiniaudioVirtualBackend(waveform="sine", amplitude=0.1, freq=1000.0)
    default_in = mb.get_default_input()
    stream = mb.open_input_stream(default_in.get("id"), samplerate=48000, channels=1)
    with stream as s:
        data = s.read(4800)  # 0.1s
        # data may be numpy array shape (frames,1)
        arr = np.asarray(data).reshape(-1)
        val_db = rms_db(arr)
        # Expected RMS dB: 20*log10(0.1/sqrt(2)) ~= -23.01 dB
        assert -25.0 < val_db < -21.0


def test_miniaudio_virtual_noise_level():
    # Test noise: amplitude acts as stddev -> RMS ~= amplitude
    mb = MiniaudioVirtualBackend(waveform="noise", amplitude=0.05)
    default_in = mb.get_default_input()
    stream = mb.open_input_stream(default_in.get("id"), samplerate=48000, channels=1)
    with stream as s:
        data = s.read(4800)
        arr = np.asarray(data).reshape(-1)
        val_db = rms_db(arr)
        # Expected ~20*log10(0.05) ~= -26.02 dB
        assert -28.0 < val_db < -24.0
