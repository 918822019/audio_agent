# 硬件抽象层（Hardware Abstraction Layer）

本目录负责统一音频设备访问接口并封装平台差异。

## 目录

- `abstraction.py`：定义 `AudioHardwareInterface` 抽象类。
- `streams.py`：`BufferedInputStream` 输入流封装。
- `backends/mock_backend.py`：开发与测试使用。
- `backends/sounddevice_backend.py`：通用后端。
- `backends/coreaudio_backend.py`：macOS 后端。
- `backends/miniaudio_virtual.py`: 基于 Miniaudio 的虚拟声卡（用于开发与跨厂商兼容性测试）。

## 快速开始

```bash
PYTHONPATH=$PWD python examples/list_devices.py
```

## 详细文档

- 模块与架构总览：`docs/architecture/架构与模块.md`
- 运行与调试入口：`docs/guides/快速开始.md`
