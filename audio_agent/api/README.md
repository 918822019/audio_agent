# api 目录说明

`audio_agent/api/` 现在按三层理解：

- 入口与共享基础设施：`server.py`、`state.py`、`events.py`、`telemetry.py`、`llm.py`
- 路由层：`routes/`
- 领域编排与实现：`services/`、`tune/`

## 规则

1. 新 HTTP 或 WebSocket 路由优先放进 `routes/`。
2. `api/` 顶层尽量只保留应用入口、共享状态和历史兼容文件。
3. 业务编排放 `services/` 或 `tune/`，不要把处理细节回塞进路由文件。
4. 通用 LLM HTTP 接口统一走 `llm.py`；调优专属 LLM 编排统一走 `services/tuning/llm_adapter.py`，`tune/` 只保留调优契约、规则解析与响应组装。

## 当前兼容约定

- `audio_tune_handlers.py`

当前仅保留 `audio_tune_handlers.py` 这个顶层兼容 shim，真实实现位于 `api/routes/audio_tune.py`。
