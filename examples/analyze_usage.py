"""示例：生成合成信号，运行信号分析函数。"""

import numpy as np
from audio_agent.analysis.fft import compute_spectrum
from audio_agent.analysis.dynamics import rms_db, peak_db, dynamic_range_db
from audio_agent.analysis.latency import estimate_delay


def make_sine(freq, sr, duration, phase=0.0):
    t = np.arange(int(sr * duration)) / float(sr)
    return 0.5 * np.sin(2 * np.pi * freq * t + phase)


def main():
    sr = 48000
    dur = 1.0
    freq = 1000.0

    # 参考信号
    ref = make_sine(freq, sr, dur)
    # 制造延迟版本（例如延迟 120 samples ~ 2.5 ms）
    delay_samples = 120
    rec = np.concatenate([np.zeros(delay_samples), ref[:-delay_samples]])
    # 加一点噪声
    rec = rec + np.random.normal(scale=1e-4, size=rec.shape)

    # 频谱
    freqs, mag = compute_spectrum(ref, sr)
    idx = np.argmin(np.abs(freqs - freq))
    print(f"Peak at {freqs[idx]:.1f} Hz magnitude {mag[idx]:.6f}")

    # 动态指标
    print("RMS dB (ref):", rms_db(ref))
    print("Peak dB (ref):", peak_db(ref))
    print("Dynamic range (dB):", dynamic_range_db(ref))

    # 延迟估计
    delay_sec, delay_samps = estimate_delay(ref, rec, sr, max_lag_seconds=0.1)
    print(
        f"Estimated delay: {delay_sec:.6f} s ({delay_samps} samples), expected {delay_samples}"
    )


if __name__ == "__main__":
    main()
