# 信号分析层（Signal Analysis Layer）

本目录提供音频分析能力，面向“输入信号 → 指标输出”的诊断场景。

## 模块

- `fft.py`：频谱计算（`compute_spectrum`）
- `dynamics.py`：电平与动态范围（`rms_db`、`peak_db`、`dynamic_range_db`）
- `latency.py`：延迟估计（`estimate_delay`）

## 使用入口

- 代码示例：`examples/analyze_demo.py`
- 详细文档：`docs/analysis.md`

## 约定

- 支持 `1-D` 或 `2-D` numpy 数组输入
- 多通道输入默认做通道平均后分析
