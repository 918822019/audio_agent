# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/analysis/analyze_demo.py
"""示例：生成合成信号并运行频谱/动态/延迟分析"""

import sys
from pathlib import Path

import numpy as np


# 函数 `_ensure_project_root_on_path`：自动注释模板，需补充详细说明（Google 风格）。
def _ensure_project_root_on_path() -> None:
    project_root = Path(__file__).resolve().parents[2]
    if str(project_root) not in sys.path:
        sys.path.insert(0, str(project_root))


_ensure_project_root_on_path()


# 函数 `main`：自动注释模板，需补充详细说明（Google 风格）。
def main():
    from audio_agent.analysis import (
        compute_spectrum,
        dynamic_range_db,
        estimate_delay,
        peak_db,
        rms_db,
    )

    sr = 48000
    t = np.linspace(0, 1.0, int(sr * 1.0), endpoint=False)
    sig = 0.5 * np.sin(2 * np.pi * 1000 * t)  # 1 kHz 正弦信号
    freqs, mag = compute_spectrum(sig, sr)
    print("Spectrum bins:", freqs[:5], "...")
    print("Peak dBFS:", peak_db(sig))
    print("RMS dBFS:", rms_db(sig))
    print("Dynamic range (peak - RMS):", dynamic_range_db(sig))

    # 延迟测试：构造一个带延迟的副本
    delay_samples = 123
    rec = np.concatenate([np.zeros(delay_samples), sig[:-delay_samples]])
    delay_s, delay_n = estimate_delay(sig, rec, sr, max_lag_seconds=0.1)
    print("Estimated delay (s, samples):", delay_s, delay_n)


if __name__ == "__main__":
    main()
