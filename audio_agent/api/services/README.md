## API Services 目录说明（面向业务开发）

如果你希望把注意力放在 Agent 行为，而不是底层实现细节，建议只关注：

- `tuning/`：调优领域主目录（推荐入口）
- `audio_agent.api.services.tuning`：高层 API façade
- `audio_agent.api.services.tuning.llm.adapter`：调优专属 LLM 编排 canonical 路径

当前 `tuning/` 目录已经按职责拆分：

- `llm/`：仅放调优相关 LLM 调用与 prompt 解析
- `tools/`：仅放 tool schema、tool registry、tool 执行语义
- `workflow/`：仅放运行编排与 payload 组装辅助
- `judgement/`：仅放 auto judge 与 A/B judge 逻辑
- `audio/`：仅放音频读取、wav 序列化与音频特征处理
- `tracing/`：仅放 trace / event instrumentation
- `responses/`：仅放响应构建与归一化
- `contracts/`：仅放结果 DTO / 契约模型
- `compat/`：仅放旧路径兼容包装

### 推荐调用入口

- `audio_agent.api.services.tuning.run_agent_tune`
- `audio_agent.api.services.tuning.parse_agent_prompt`
- `audio_agent.api.services.tuning.judge_agent_ab`

这些入口已经把底层实现（LLM 调用、A/B 评测、trace、payload 组装）封装在 `tuning/` 内。

### 兼容文件（尽量不要新增依赖）

- `audio_agent.api.services.tuning_service`：兼容旧调用路径的包级别名
- `tuning_llm.py`：历史实现聚合层（正在持续拆分）
- `audio_agent.api.services.tuning_port`：接口端口与适配的包级别名

如果需要服务级入口兼容模块，使用 `audio_agent.api.services.tuning.compat.service`；
不要再向 `audio_agent.api.services.tuning.service` 旧路径新增实现。

新增业务逻辑时，优先放到 `tuning/` 子目录并通过 `tuning/__init__.py`
暴露高层能力。
