# audio_agent 包目录说明

`audio_agent/` 现在按三类内容理解：

- 业务主层：`analysis/`、`agent/`、`api/`、`app/`、`backend/`、`decision/`、`domain/`、`hardware/`、`llm/`、`observability/`
- 扩展层：`extensions/`
- 兼容层：`request/`、`mcp/`

## 目录判定规则

1. 新业务逻辑优先放到业务主层目录，不新增到兼容层。
2. 第三方集成、请求脚本、样例资产统一进入 `extensions/`。
3. `request/` 只保留旧入口转发，不再承载真实实现。
4. `mcp/` 只保留兼容入口转发（如能力探测），真实实现放在业务域目录。
5. 包顶层目录要保持“有明确职责、且有真实内容”，空壳目录应及时清理。

## 当前收敛结果

- 包顶层的示例音频已从旧 `data/` 迁到 `extensions/assets/demo_audio/`。
- `extensions/request_tools/` 直接依赖新的资产目录。
- `request/` 继续保留为 shim，避免旧调用立即失效。
- 调优编排的 canonical 路径已抬到 `audio_agent/agent/tuning/`，
  `audio_agent/api/services/tuning_llm.py` 与 `audio_agent/api/services/tuning/workflow/*`
  仅保留兼容 shim。
- 硬件能力探测的 canonical 路径为 `audio_agent/hardware/capabilities.py`，
  `audio_agent/mcp/` 仅保留兼容 shim。

## 推荐修改路径

- 调优 Agent 编排：`audio_agent/agent/tuning/`
- 调优 API 兼容/服务组合：`audio_agent/api/services/tuning/`
- 请求工具：`audio_agent/extensions/request_tools/`
- 样例资产：`audio_agent/extensions/assets/`
- 统一日志：`audio_agent/logs.py`

如果一个文件既不是主链路代码，也不是扩展能力，又只是演示素材，它就不应该继续留在包顶层。
