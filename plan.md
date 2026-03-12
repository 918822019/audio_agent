# 硬件抽象层（HAL）实现计划

## 背景

本计划针对 `AudioHardwareInterface` 及其后端实现，目的是为上层提供统一、可测试、跨平台的声卡访问接口。

## 目标

- 提供统一设备枚举、默认设备查询、采样率支持检测、流打开接口。
- 提供可替换的后端实现（Mock、sounddevice、平台专有驱动封装）。
- 支持单元测试与模拟模式，便于 CI 验证。

## 任务清单

- 1. 定义 `AudioHardwareInterface` API — 状态：已完成
  - 验收：接口文档存在，已实现 `abstraction.py`
- 2. 实现 `MockBackend`（用于开发/测试） — 状态：已完成
  - 验收：能列出模拟设备并返回稳定的空流（`backends/mock_backend.py`）
- 3. 实现 `SoundDeviceBackend`（基于 `sounddevice`） — 状态：已完成
  - 验收：在安装依赖时能枚举真实设备并打开输入流（`backends/sounddevice_backend.py`）
- 4. 实现 Windows 后端（WASAPI/ASIO 封装） — 状态：未开始
  - 验收：提供 Windows 特有后端封装（可使用 pywin32、C++ 扩展或厂商 SDK）
- 5.  实现 macOS 后端（Core Audio 封装） — 状态：已完成
- 验收：已实现 `CoreAudioBackend`（AVFoundation 枚举 + sounddevice 回退），并提供基于 `AVAudioEngine` 的输入流包装（见 `audio_agent/hardware/backends/coreaudio_backend.py`）
- 6. 实现 Linux 后端（ALSA/JACK 封装） — 状态：未开始
  - 验收：支持 ALSA 与/或 JACK，能进行设备枚举与流读写
 ll Request 检查包含测试与格式化步骤
- 10. 编写文档与示例（`README.md`、`examples`） — 状态：已完成（基础文档/示例）

## 估时（粗略）

- 定义与现有代码完善：0.5 天（已完成）
- 平台后端各：每个平台 2–4 天（取决于是否需要 C++ 插件与 SDK）
- 异步流与缓冲：2 天
- 单元测试与 CI：1–2 天

## 验收标准（总体）

- 在没有物理设备的环境下，项目仍能通过 Mock 后端完成全部单元测试。
- 在具备目标平台时，`SoundDeviceBackend`/平台后端能枚举设备并打开输入流；延迟与缓冲可测量。

## 下一步（建议）

当前已完成 macOS 后端与初步 AVAudioEngine 输入流实现。建议按优先级继续：

1. 完善异步流与缓冲（低延迟路径）：补充回调接口、配置化缓冲、延迟测量；（优先级建议：高）
2. 实现 Windows 后端（WASAPI/ASIO）或 Linux 后端（ALSA/JACK），任选一项作为下一平台扩展；（优先级建议：中）
3. 为抽象层添加单元测试（基于 `MockBackend`）并在 CI 中运行；（优先级建议：中高）

如果你同意，我将接着完成第 1 项（完善异步流与缓冲），或者按你指示切换到实现特定平台后端或测试套件。
