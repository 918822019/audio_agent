# 示例导航

本目录包含音频 Agent 的官方可运行示例。
当前已按场景分组，根目录同名脚本仅保留兼容启动入口。

## 目录结构

- `examples/startup/`：启动与本地预览
- `examples/analysis/`：分析层示例
- `examples/decision/`：决策层示例
- `examples/hardware/`：设备与流读取示例
- `examples/realtime/`：实时调优示例
- `examples/api/`：接口直调脚本
- `examples/integration/`：集成测试脚本

> 兼容说明：`examples/*.py` 与 `examples/*.sh` 根目录旧脚本仍可运行，
> 但 canonical 位置以上述分组目录为准。

## 快速开始

### 1. 硬件配置与列表

查看系统中可用的音频设备：

```bash
python examples/hardware/list_devices.py
```

### 2. 音频实时分析

#### 演示 A1：模拟音频分析

```bash
python examples/analysis/analyze_demo.py
```

- **功能**: 从预生成的 WAV 文件读取音频，计算频谱、RMS、峰值、动态范围、延迟
- **输出**: 打印分析指标
- **场景**: 验证分析层功能

#### 演示 A2：实时麦克风分析

```bash
python examples/analysis/analyze_live.py
```

- **功能**: 从系统默认麦克风实时采集，持续计算和展示分析指标
- **输出**: 每秒更新控制台显示
- **场景**: 实时监控音频特征

#### 演示 A3：分析用法教程

```bash
python examples/analysis/analyze_usage.py
```

- **功能**: 演示 `analysis` 模块的各种分析函数
- **包含**: FFT、RMS、峰值、动态范围、延迟估算
- **场景**: 理解分析模块 API

### 3. 决策引擎

```bash
python examples/decision/decision_demo.py
```

- **功能**: 演示决策引擎如何将分析指标转化为调优动作
- **流程**: 读取音频 → 分析 → 决策 → 执行调优
- **输出**: 决策历史、推荐动作
- **场景**: 测试决策层和执行器

### 4. 音频数据流

```bash
python examples/hardware/stream_demo.py
```

- **功能**: 演示硬件层如何处理音频流缓冲和采样
- **场景**: 理解 `BufferedInputStream` 工作原理
- **输出**: 打印接收到的帧数和采样数据

### 5. 后端服务

#### 运行 API 服务器（同时挂载前端）

```bash
python examples/startup/run_backend.py
```

- **功能**: 启动 FastAPI 后端，挂载前端页面
- **前端入口**:
  - 开发者平台: http://127.0.0.1:9000/static/developer.html
  - 用户平台: http://127.0.0.1:9000/static/user.html
- **场景**: 完整集成测试

#### 运行仅后端（无前端）

```bash
python examples/startup/run_backend.py --no-frontend
```

#### 前端开发服务器

```bash
python examples/startup/serve_frontend.py
```

- **启动**: 前端 live server（需要 Node.js）
- **场景**: 前端开发调试

### 6. 实时微调

#### 实时麦克风调优

```bash
python examples/realtime/run_mic_realtime.py
```

- **功能**: 从麦克风捕获、分析、决策、apply 调优参数
- **交互**: 命令行输入指令调整参数
- **场景**: 实时交互式音频调优

#### 虚拟设备调优

```bash
python examples/realtime/run_virtual_realtime.py
```

- **功能**: 使用虚拟音频设备（如 OSC.js）进行调优演示
- **场景**: 不需要物理设备的调优测试

### 7. AB 测试

```bash
python examples/api/ab_judge_real_call.py
```

- **功能**: 调用 AB 评测工具，对比两个音频样本
- **输入**: 参考音频 + 测试音频
- **输出**: 评测结果（更好/更差/相同）
- **场景**: 音质对比验证

### 8. 集成测试

#### macOS 集成测试

```bash
bash examples/integration/run_macos_integration.sh
```

或

```bash
python examples/integration/macos_integration_test.py
```

- **功能**: 运行完整的 macOS 平台集成测试
- **覆盖**: 硬件 → 分析 → 决策 → 前端 API
- **场景**: 验证系统在实际 macOS 环境中的可用性

---

## 示例分类

### 按模块

| 模块        | 示例路径                                                                            |
| ----------- | ----------------------------------------------------------------------------------- |
| Analysis    | `analysis/analyze_demo.py`, `analysis/analyze_live.py`, `analysis/analyze_usage.py` |
| Decision    | `decision/decision_demo.py`                                                         |
| Hardware    | `hardware/list_devices.py`, `hardware/stream_demo.py`                               |
| Startup     | `startup/run_backend.py`, `startup/serve_frontend.py`, `startup/run_app.py`         |
| Realtime    | `realtime/run_mic_realtime.py`, `realtime/run_virtual_realtime.py`                  |
| API         | `api/ab_judge_real_call.py`                                                         |
| Integration | `integration/macos_integration_test.py`                                             |

### 按场景

| 场景     | 示例命令                                                         |
| -------- | ---------------------------------------------------------------- |
| 快速验证 | `python examples/analysis/analyze_demo.py`                       |
| 开发调试 | `python examples/startup/run_backend.py` + http://127.0.0.1:9000 |
| 实时测试 | `python examples/realtime/run_mic_realtime.py`                   |
| 完整验证 | `python examples/integration/macos_integration_test.py`          |

---

## 常见问题

### Q: 如何选择运行哪个示例？

**A**: 按开发阶段选择：

- **理解功能**: `analysis/analyze_demo.py` → `decision/decision_demo.py` → `hardware/stream_demo.py`
- **集成开发**: `startup/run_backend.py` + 前端
- **生产验证**: `integration/macos_integration_test.py`

### Q: 示例是否需要真实硬件？

**A**: 大多数示例都能在没有硬件的情况下运行（使用模拟数据）。  
只有 `analyze_live.py` 和 `run_mic_realtime.py` 需要真实音频设备。

### Q: 如何修改示例参数？

**A**: 编辑各 Python 文件顶部的配置常量，或在命令行传入参数。

---

## 最佳实践

✅ **运行顺序**（适合新开发者）:

1. `python examples/hardware/list_devices.py` → 确认硬件
2. `python examples/analysis/analyze_demo.py` → 理解分析
3. `python examples/decision/decision_demo.py` → 理解决策
4. `python examples/startup/run_backend.py` → 全系统集成
5. `python examples/integration/macos_integration_test.py` → 最终验证

✅ **调试技巧**:

- 在示例代码中添加 `import logging; logging.basicConfig(level=logging.DEBUG)`
- 查看 `logs/` 目录中的日志文件
- 使用 `--verbose` 标志（如果支持）

❌ **常见错误**:

- 运行 `analyze_live.py` 时没有录音权限 → 检查系统权限
- 导入错误 → 运行 `pip install -r requirements.txt` 更新依赖
- 前端加载失败 → 确保 `python examples/run_backend.py` 正常运行

---

**最后更新**: 2026-03-18  
**示例总数**: 12+ 个官方示例
