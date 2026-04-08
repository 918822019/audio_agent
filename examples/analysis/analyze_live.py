# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：examples/analysis/analyze_live.py
"""实时采样示例：使用 sounddevice 录音并运行信号分析。"""

import argparse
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
    parser = argparse.ArgumentParser()
    parser.add_argument("--duration", type=float, default=2.0)
    parser.add_argument("--samplerate", type=int, default=48000)
    parser.add_argument("--channels", type=int, default=1)
    args = parser.parse_args()

    try:
        import sounddevice as sd  # type: ignore[import-untyped]
    except Exception:
        print("sounddevice 不可用；请在当前虚拟环境安装后再执行实时采样。")
        sys.exit(1)

    from audio_agent.analysis.fft import compute_spectrum
    from audio_agent.analysis.dynamics import rms_db, peak_db, dynamic_range_db

    sr = args.samplerate
    duration = args.duration
    channels = args.channels

    print(f"Recording {duration}s @ {sr}Hz, channels={channels}...")
    frames = int(sr * duration)
    rec = sd.rec(frames, samplerate=sr, channels=channels, dtype="float32")
    sd.wait()
    rec = np.asarray(rec)
    if rec.ndim > 1 and rec.shape[1] == 1:
        rec = rec[:, 0]

    # 动态指标
    print("RMS dB:", rms_db(rec))
    print("Peak dB:", peak_db(rec))
    print("Dynamic range dB:", dynamic_range_db(rec))

    # 频谱（截取前 0.1 秒）
    win = rec[: int(0.1 * sr)]
    freqs, mag = compute_spectrum(win, sr)
    top_idx = np.argsort(mag)[-5:][::-1]
    print("Top spectral bins:")
    for i in top_idx:
        print(f"  {freqs[i]:.1f} Hz: {mag[i]:.6f}")


if __name__ == "__main__":
    main()
