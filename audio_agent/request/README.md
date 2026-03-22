## request 目录说明

该目录为历史兼容层（shim），保留旧脚本入口，实际实现已迁移到：

- `audio_agent/extensions/request_tools/`

### 使用建议

- 新代码请直接依赖 `audio_agent/extensions/request_tools/`
- `request/` 仅用于兼容历史调用，不建议新增业务逻辑

### 产物文件

- 本目录中的 `.wav` 为临时运行产物，不纳入版本控制
