## API Services 目录说明（面向业务开发）

如果你希望把注意力放在 Agent 行为，而不是底层实现细节，建议只关注：

- `tuning/`：调优领域主目录（推荐入口）
- `audio_agent.api.services.tuning`：高层 API façade
- `audio_agent.api.services.tuning.llm_adapter`：调优专属 LLM 编排 canonical 路径

### 推荐调用入口

- `audio_agent.api.services.tuning.run_agent_tune`
- `audio_agent.api.services.tuning.parse_agent_prompt`
- `audio_agent.api.services.tuning.judge_agent_ab`

这些入口已经把底层实现（LLM 调用、A/B 评测、trace、payload 组装）封装在 `tuning/` 内。

### 兼容文件（尽量不要新增依赖）

- `audio_agent.api.services.tuning_service`：兼容旧调用路径的包级别名
- `tuning_llm.py`：历史实现聚合层（正在持续拆分）
- `audio_agent.api.services.tuning_port`：接口端口与适配的包级别名

新增业务逻辑时，优先放到 `tuning/` 子目录并通过 `tuning/__init__.py`
暴露高层能力。
