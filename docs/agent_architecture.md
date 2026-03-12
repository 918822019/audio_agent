---
title: 智能声卡调试 Agent 架构
---

# 智能声卡调试 Agent 架构

本文描述当前仓库的实际分层与调用关系，用于指导开发、扩展与排障。

## 架构总览

```mermaid
graph TD
    A[应用层 examples/测试入口] --> B[决策层 decision]
    A --> C[硬件层 hardware]
    C --> D[平台后端 backends]
    A --> E[分析层 analysis]
    E --> B
    B --> F[动作执行/参数调整]
```

## 分层职责

### 1) 应用层（入口层）

- 主要位于 `examples/`
- 负责组织采集、分析、决策的执行顺序
- 不承载复杂算法，仅做流程编排与结果展示

### 2) 硬件抽象层（`audio_agent/hardware`）

- 通过 `AudioHardwareInterface` 统一设备枚举与流打开接口
- 通过 `BufferedInputStream` 统一低延迟输入流读取路径
- 平台差异封装在 `backends/` 中，避免上层分支判断

### 3) 分析层（`audio_agent/analysis`）

- 输入：音频帧或信号数组
- 输出：频谱、电平、动态范围、延迟等可决策指标
- 设计目标：函数式、可组合、低耦合

### 4) 决策层（`audio_agent/decision`）

- `RuleSet` 根据指标生成候选动作
- `Policy` 从候选动作中筛选最终动作
- `ActionExecutor` 执行动作并记录历史

## 典型数据流

1. 入口脚本从硬件层拉取实时音频帧。
2. 分析层计算 `rms/peak/latency` 等指标。
3. 指标作为 `metrics` 输入决策层。
4. 决策层输出动作并执行，产生可追踪结果。

## 设计边界

- 硬件层不关心分析算法细节。
- 分析层不关心设备与驱动细节。
- 决策层只依赖指标字典，不直接操作音频流。

该边界可以降低模块耦合，便于独立测试与替换实现。

## 后续演进方向

- 在决策层引入配置化规则（YAML/JSON）
- 在硬件层补齐 Windows/Linux 专有后端
- 在分析层增加更多稳定性指标（抖动、LUFS、THD）
