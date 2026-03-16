# 信号分析层（Signal Analysis Layer）

本目录提供音频分析能力，面向“输入信号 → 指标输出”的诊断场景，重点覆盖：

- 通用质量评估（SNR / THD / 频带能量）
- 时频统计特征（ZCR / 谱形状 / 谱流量 / 动态）
- 声卡调校特征（频响偏差 / 立体声一致性 / 工频嗡声 / 噪声底 / 削波事件）

## 模块

- `fft.py`：频谱计算（`compute_spectrum`）
- `dynamics.py`：电平与动态范围（`rms_db`、`peak_db`、`dynamic_range_db`）
- `latency.py`：延迟估计（`estimate_delay`）
- `metrics.py`：质量与统计特征（统一入口：`extract_features`）

## 使用入口

- Python API：`from audio_agent.analysis import ...`
- 统一提取：`extract_features(signal, samplerate)` 返回扁平 `Dict[str, float]`

## 输入约定

- 支持 `1-D` 或 `2-D` numpy 数组
- 多通道默认通道平均；立体声一致性函数会按双通道处理（单通道自动复制）
- 默认 `ref=1.0`（dBFS 语义）

---

## 特征总览（metrics）

### A. 经典指标
- `snr_db`
- `thd_percent`
- `band_levels_db`
- `estimate_noise_rms`

### B. 时频统计
- `zero_crossing_rate`
- `spectral_shape_features`（centroid/bandwidth/rolloff/flatness）
- `spectral_flux`
- `harmonic_ratio`（含 `hnr_db_approx`）
- `autocorr_pitch_confidence`
- `crest_factor_db`
- `short_time_energy_stats`
- `silence_ratio`
- `rms_fluctuation_db`
- `dynamic_range_percentile_db`
- `spectral_contrast`

### C. 声卡调校增强
- `frequency_response_deviation_db`（mean/p95/max）
- `stereo_consistency`（电平差/相关/延迟）
- `hum_components_db`（工频基波+谐波+总量）
- `noise_floor_dbfs`（普通 + A-weight 近似）
- `clipping_events`（事件数与每秒率）
- `clipping_ratio`
- `dc_offset`

### D. 语音相关
- `yin_f0`
- `f0_stats`
- `voice_activity_ratio`
- `wpm_from_transcript`
- `wpm_estimate`
- `pitch_change_rate`

---

## 推荐的声卡调校流程（实操）

1. **电平与削波**
   - 看 `rms_db`, `crest_factor_db`, `clipping_ratio`, `clip_event_count`
   - 先保证无削波，再调目标电平

2. **底噪与工频**
   - 看 `noise_floor_dbfs`, `noise_floor_a_weighted_dbfs`, `hum_total_db`
   - 检查供电/地线/屏蔽与增益链路

3. **频响**
   - 看 `fr_dev_db_mean/p95/max`
   - 结合粉噪或扫频做 EQ 微调

4. **立体声一致性**
   - 看 `lr_level_diff_db`, `lr_corr`, `lr_delay_ms`
   - 排查接线相位、左右增益不一致

5. **稳定度**
   - 看 `rms_fluctuation_db`, `spectral_flux_mean`
   - 评估长期运行波动

---

## 测试

- `audio_agent/analysis/tests/test_metrics.py` 覆盖主要特征行为与关键边界；
- `conftest.py` 已确保本地测试可正确导入 `audio_agent` 包。
