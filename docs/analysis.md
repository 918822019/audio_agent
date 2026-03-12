# 信号分析层

信号分析层位于 `audio_agent/analysis/`，目前包含三个核心模块：

- `fft.py`：频谱计算（单边谱）
- `dynamics.py`：RMS、峰值、动态范围
- `latency.py`：基于互相关的延迟估计

## 统一输入约定

- 输入可为单声道 `1-D ndarray`，也可为多通道 `2-D ndarray`
- 多通道时默认做通道平均（mix down）后计算
- 建议输入浮点 PCM，范围 `[-1.0, 1.0]`

## `fft.compute_spectrum`

函数签名：

```python
compute_spectrum(signal, samplerate, n_fft=None) -> (freqs, magnitude)
```

行为说明：

- 使用 Hann 窗后执行 `rfft`
- 若 `n_fft` 为空，自动取不小于输入长度的 2 次幂
- 返回频率轴（Hz）和线性幅值

适用场景：

- 频谱峰值定位
- 谐波/噪声粗略观察

## `dynamics` 模块

- `rms_db(signal, ref=1.0)`：返回 dBFS RMS
- `peak_db(signal, ref=1.0)`：返回 dBFS 峰值
- `dynamic_range_db(signal, ref=1.0)`：返回 `peak - rms`

边界行为：

- 若输入静音，`rms_db` 和 `peak_db` 返回 `-inf`
- 若任一为 `-inf`，`dynamic_range_db` 返回 `0.0`

## `latency.estimate_delay`

函数签名：

```python
estimate_delay(reference, recorded, samplerate, max_lag_seconds=1.0) -> (delay_seconds, delay_samples)
```

行为说明：

- 使用 FFT 互相关估计延迟
- 正延迟含义：`recorded` 相比 `reference` 更滞后
- 使用 `max_lag_seconds` 限定搜索窗口，避免错误匹配

## 最小示例

```python
from audio_agent.analysis.fft import compute_spectrum
from audio_agent.analysis.dynamics import rms_db, peak_db
from audio_agent.analysis.latency import estimate_delay

freqs, mag = compute_spectrum(frame, samplerate=48000)
rms = rms_db(frame)
peak = peak_db(frame)
delay_s, delay_n = estimate_delay(ref, rec, samplerate=48000)
```

## 实战建议

- 实时场景用固定帧长（如 256/512/1024）
- 延迟测量尽量使用带明显瞬态的参考信号
- 指标异常时先排查输入数据质量，再排查算法参数
