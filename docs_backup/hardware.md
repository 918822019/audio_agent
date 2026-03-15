# 硬件抽象层

硬件抽象层位于 `audio_agent/hardware/`，目标是为上层提供统一接口，屏蔽平台差异。

## 目录结构

- `abstraction.py`：抽象接口定义
- `streams.py`：统一输入流封装（含回调与线程回退）
- `backends/`：平台或通用后端实现
  - `mock_backend.py`
  - `sounddevice_backend.py`
  - `coreaudio_backend.py`
  - `windows_backend.py`（占位）
  - `linux_backend.py`（占位）

## 抽象接口（`AudioHardwareInterface`）

核心能力：

- `list_devices()`：列出设备
- `get_default_input()` / `get_default_output()`：获取默认设备
- `get_device_info(device_id)`：读取设备信息
- `supports_sample_rate(device_id, rate)`：采样率支持判断
- `open_input_stream(device_id, samplerate, channels)`：打开输入流

该接口是上层代码与具体后端解耦的关键边界。

## 输入流管理（`BufferedInputStream`）

`BufferedInputStream` 封装两条路径：

1. 若 `sounddevice` 可用，优先使用回调模式（低延迟）。
2. 否则回退到后端 `open_input_stream`，在后台线程中持续 `read`。

对上层统一表现为：

- `start()`：启动并交付音频帧给回调函数
- `stop()`：停止并清理资源

## 后端选择建议

- 开发/测试：优先 `MockBackend`
- 通用跨平台：`SoundDeviceBackend`
- macOS 专项：`CoreAudioBackend`
- Windows/Linux：建议在现有占位后端上逐步补齐

## 常见扩展点

- 新增平台后端：实现 `AudioHardwareInterface` 即可接入
- 增加设备能力探测：在 `get_device_info` 返回结构中扩展字段
- 增加流统计：在 `BufferedInputStream` 回调链路中加入统计聚合
