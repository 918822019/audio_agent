# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/analysis/analyze_usage.py
"""示例：生成合成信号，运行信号分析函数。"""

import sys
from pathlib import Path
import numpy as np


# 函数 `_ensure_project_root_on_path`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


# 函数 `make_sine`：自动注释模板，需补充详细说明（Google 风格）。
def make_sine(freq, sr, duration, phase=0.0):
    t = np.arange(int(sr * duration)) / float(sr)
    return 0.5 * np.sin(2 * np.pi * freq * t + phase)


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    from audio_agent.analysis.dynamics import dynamic_range_db, peak_db, rms_db
    from audio_agent.analysis.fft import compute_spectrum
    from audio_agent.analysis.latency import estimate_delay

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
        "Estimated delay: "
        f"{delay_sec:.6f} s ({delay_samps} samples), "
        f"expected {delay_samples}"
    )


if __name__ == "__main__":
    main()
