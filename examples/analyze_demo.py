"""示例：生成合成信号并运行频谱/动态/延迟分析"""

import numpy as np

from audio_agent.analysis import (
    compute_spectrum,
    rms_db,
    peak_db,
    dynamic_range_db,
    estimate_delay,
)


def main():
    sr = 48000
    t = np.linspace(0, 1.0, int(sr * 1.0), endpoint=False)
    sig = 0.5 * np.sin(2 * np.pi * 1000 * t)  # 1 kHz tone
    freqs, mag = compute_spectrum(sig, sr)
    print("Spectrum bins:", freqs[:5], "...")
    print("Peak dBFS:", peak_db(sig))
    print("RMS dBFS:", rms_db(sig))
    print("Dynamic range (peak - RMS):", dynamic_range_db(sig))

    # latency test: create a delayed copy
    delay_samples = 123
    rec = np.concatenate([np.zeros(delay_samples), sig[:-delay_samples]])
    delay_s, delay_n = estimate_delay(sig, rec, sr, max_lag_seconds=0.1)
    print("Estimated delay (s, samples):", delay_s, delay_n)


if __name__ == "__main__":
    main()
