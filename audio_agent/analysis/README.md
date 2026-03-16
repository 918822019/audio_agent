# 信号分析层（Signal Analysis Layer）

本目录提供音频分析能力，面向“输入信号 → 指标输出”的诊断场景。

## 模块

- `fft.py`：频谱计算（`compute_spectrum`）
- `dynamics.py`：电平与动态范围（`rms_db`、`peak_db`、`dynamic_range_db`）
- `latency.py`：延迟估计（`estimate_delay`）
- `metrics.py`：质量与统计特征（SNR、THD、分带能量、F0、VAD 及更多分析特征）

## 使用入口

- 代码示例：`examples/analyze_demo.py`
- 详细文档：`docs/analysis.md`

## 约定

- 支持 `1-D` 或 `2-D` numpy 数组输入
- 多通道输入默认做通道平均后分析

## 新增特征（metrics）

除原有 `snr_db / thd_percent / band_levels_db / estimate_noise_rms` 外，还提供：

- `zero_crossing_rate`：过零率统计（均值/方差/中位数）
- `spectral_shape_features`：谱质心、谱带宽、谱滚降、谱平坦度
- `spectral_flux`：帧间频谱变化速率（时变程度）
- `harmonic_ratio`：谐波占比与近似 HNR（dB）
- `autocorr_pitch_confidence`：基于自相关的音高置信度统计
- `clipping_ratio`：削波样本占比
- `dc_offset`：直流偏置
- `envelope_attack_release`：包络攻击/释放速度统计
- `dynamic_range_percentile_db`：分位动态范围（P95-P5）
- `spectral_contrast`：简化谱对比度（子带峰谷差）
- `crest_factor_db`：峰值因子（dB）
- `short_time_energy_stats`：短时能量统计（均值/方差/分位数）
- `silence_ratio`：静音占比（低于阈值 dBFS 的帧比例）
- `rms_fluctuation_db`：RMS 时变波动（dB 标准差）

### 面向声卡调校新增

- `frequency_response_deviation_db`：频响偏离目标曲线（mean/p95/max）
- `stereo_consistency`：左右声道一致性（电平差、相关、延迟）
- `hum_components_db`：50/60Hz 工频及谐波分量与总量
- `noise_floor_dbfs`：噪声底与 A 加权近似噪声底
- `clipping_events`：削波事件数与每秒事件率

- `extract_features`：统一聚合特征接口，返回扁平 `Dict[str, float]`（自动并入上述特征）
