# 信号分析层（Signal Analysis Layer）

本目录提供音频分析能力，面向“输入信号 → 指标输出”的诊断场景，重点覆盖：

- 通用质量评估（SNR / THD / 频带能量）
- 时频统计特征（ZCR / 谱形状 / 谱流量 / 动态）
- 声卡调校特征（频响偏差 / 立体声一致性 / 工频嗡声 / 噪声底 / 削波事件）

## 模块

- `dsp/`：DSP canonical 实现
  - `base.py`：DSP 抽象基类与参数范围校验
  - `compressor.py` / `equalizer.py` / `reverb.py` / `limiter.py`：具体算子
  - `chain.py`：`DSPChain` 串联执行
  - `dsp_operators.py` 旧路径仅保留兼容转发
- `constraints/`：约束校验 canonical 实现
  - `constants.py`：约束阈值常量
  - `checks.py`：安全检查与 THD 估计
  - `validator.py`：`AudioConstraintValidator`
  - `constraint_validator.py` 旧路径仅保留兼容转发
- `fft.py`：频谱计算（`compute_spectrum`）
- `dynamics.py`：电平与动态范围（`rms_db`、`peak_db`、`dynamic_range_db`）
- `latency.py`：延迟估计（`estimate_delay`）
- `features/`：分析指标 canonical 实现
  - `quality.py`：SNR / THD / 频段能量 / 噪声估计
  - `calibration.py`：频响偏差 / 立体声一致性 / 工频 / 噪声底 / 削波事件
  - `statistics.py`：时频统计 / 动态 / 稳定度
  - `voice.py`：YIN / VAD / 语速 / 音高变化
  - `pipeline.py`：统一提取入口 `extract_features`
  - `metrics.py` 旧路径仅保留兼容转发
- `environment/`：环境感知 canonical 实现
  - `models.py`：环境类型与分析结果模型
  - `separation.py`：源分离抽象
  - `processing.py`：环境感知处理器
  - `streaming.py`：实时流缓冲与统计
  - `world_aware.py` 旧路径仅保留兼容转发
- `retrieval/`：Audio-RAG / 风格检索增强能力
  - canonical 实现：`retrieval/audio_rag.py`
  - 数据模型：`retrieval/models.py`
  - 向量模拟：`retrieval/embedding.py`
  - `audio_rag.py` 旧路径仅保留兼容转发

## 使用入口

- Python API：`from audio_agent.analysis import ...`
- DSP：`from audio_agent.analysis.dsp import DSPChain`
- 约束：`from audio_agent.analysis.constraints import AudioConstraintValidator`
- 统一提取：`from audio_agent.analysis.features import extract_features`
- 兼容入口：`from audio_agent.analysis.metrics import extract_features`
- 环境感知：`from audio_agent.analysis.environment import EnvironmentAwareProcessor`
- Audio-RAG：`from audio_agent.analysis.retrieval import AudioRAGSystem`

## 输入约定

- 支持 `1-D` 或 `2-D` numpy 数组
- 多通道默认通道平均；立体声一致性函数会按双通道处理（单通道自动复制）
- 默认 `ref=1.0`（dBFS 语义）

---

## 特征总览（features / metrics compat）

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

## 指标说明总表（如何计算 & 有什么作用）

| 指标                              | 计算方式（简述）                               | 作用 / 典型用途                       |
| --------------------------------- | ---------------------------------------------- | ------------------------------------- |
| `rms_db`                          | `20*log10(rms/ref)`                            | 衡量平均能量电平，做增益/响度基线判断 |
| `peak_db`                         | `20*log10(max(abs(x))/ref)`                    | 检查峰值余量，预防削波                |
| `dynamic_range_db`                | `peak_db - rms_db`                             | 粗看动态范围，评估压缩程度            |
| `estimate_noise_rms`              | 分帧 RMS 后取低分位帧聚合                      | 估计背景噪声基线                      |
| `snr_db`                          | `20*log10(signal_rms/noise_rms)`（可自动估噪） | 衡量信号清晰度                        |
| `thd_percent`                     | 基频与谐波幅值比：`sqrt(sum(h^2))/fund*100`    | 评估失真与非线性                      |
| `band_levels_db`                  | 各频段内幅值 RMS 转 dB                         | 快速看低/中/高频能量分布              |
| `frequency_response_deviation_db` | 频谱相对目标斜率偏差（去整体增益）             | 评估频响平坦度，辅助 EQ 调整          |
| `stereo_consistency`              | 左右声道电平差、相关系数、互相关时延           | 排查声像偏移、相位/接线问题           |
| `hum_components_db`               | 提取 50/60Hz 及谐波附近能量                    | 定位工频嗡声与供电干扰                |
| `noise_floor_dbfs`                | 低分位噪声 RMS 转 dB（含 A-weight 近似）       | 评估底噪水平与听感噪声                |
| `clipping_ratio`                  | `mean(abs(x)>=threshold)`                      | 削波样本占比，快速风险告警            |
| `clipping_events`                 | 连续超阈值段计数 + 每秒事件率                  | 区分偶发尖峰 vs 持续过载              |
| `dc_offset`                       | `mean(x)`                                      | 检查直流偏置，避免后级失真/头间隙损失 |
| `zero_crossing_rate`              | 帧内符号翻转比例统计                           | 区分噪声性/清音性，辅助 VAD           |
| `spectral_shape_features`         | 质心/带宽/滚降/平坦度                          | 描述音色亮度、频谱扩展和噪声性        |
| `spectral_flux`                   | 相邻帧归一化谱差距离                           | 反映时变程度、瞬态活跃度              |
| `harmonic_ratio`                  | 自相关峰值与零延迟比（含 HNR 近似）            | 衡量谐波结构与噪声混入                |
| `autocorr_pitch_confidence`       | 自相关候选峰强度归一化统计                     | 基频可置信度评估                      |
| `short_time_energy_stats`         | 帧能量均值/方差/分位数                         | 描述能量分布与稳定性                  |
| `silence_ratio`                   | 低于阈值 dB 的帧占比                           | 估计静音比例、可用于分段              |
| `rms_fluctuation_db`              | 帧 RMS(dB) 标准差                              | 评估电平波动和系统稳定性              |
| `dynamic_range_percentile_db`     | 帧 RMS(dB) 的 `P_high - P_low`                 | 比 peak-rms 更稳健的动态范围          |
| `spectral_contrast`               | 子带内 `P90-P10` 并统计                        | 表征频谱峰谷层次感                    |
| `yin_f0`                          | 简化 YIN 帧级基频估计                          | 获取基频轨迹（说话/歌声）             |
| `f0_stats`                        | 对有效 F0 求 mean/median/valid_ratio           | 汇总音高中心与可用性                  |
| `voice_activity_ratio`            | 基于帧 RMS 分位阈值的有声占比                  | 粗粒度 VAD 比例指标                   |
| `wpm_from_transcript`             | `词数 / (时长分钟)`                            | 有文本时估计语速                      |
| `wpm_estimate`                    | 无文本时基于 VAD 与平均词速近似                | 无 ASR 场景下语速粗估                 |
| `pitch_change_rate`               | 有效 F0 相邻差分均值 / hop 秒                  | 评估音高变化速度（抑扬起伏）          |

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

## 精度与误差来源建议

当前实现主要使用 `float64`，数值精度通常足够。  
更常见误差来源在于：

- FFT 点数（频率分辨率）
- 窗长/步长（时间分辨率）
- 信号自身 SNR 与测试音质量

建议优先优化采集与参数，而不是盲目提高数值位宽。

---

## 测试

- `audio_agent/analysis/tests/test_metrics.py` 覆盖主要特征行为与关键边界；
- `conftest.py` 已确保本地测试可正确导入 `audio_agent` 包。
