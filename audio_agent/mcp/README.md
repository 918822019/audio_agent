# mcp 目录说明

该目录为历史兼容层（shim）。

## 作用

- 保留旧导入路径（例如 `audio_agent.mcp.hardware_capabilities`）。
- 真实实现已下沉到业务域目录（当前为 `audio_agent/hardware/capabilities.py`）。

## 约定

1. 不在本目录新增业务逻辑。
2. 本目录文件只允许做 re-export / shim 转发。
