# 计划与待办（更新于当前代码状态）

> 说明：本文件记录“尚未完成或进行中”的事项；已完成项保留简要记录，便于追踪里程碑。

---

## 已完成（近期）

### Phase 2（收尾）✅
- [x] 调音编排与配置优化边界测试补齐（orchestrator / profile_optimizer）
- [x] 相关测试用例补充并通过（含边界条件）
- [x] Phase 2 在计划中勾选完成

对应提交：
- `08f33ec` — `test: 补充调音编排与配置优化边界测试并勾选Phase2完成`

### Phase 2.5-1（多目标评分函数）✅
- [x] 在 `orchestrator` 引入多目标综合评分（combined_score）
  - 响度误差项
  - 动态范围惩罚项
  - 峰值惩罚项
- [x] 每步 history 记录 `combined_score`
- [x] 输出 `best_score`、`best_step`
- [x] 完成事件与接口结果透传最佳分数/步数

对应提交：
- `9e7aac5` — `feat: 增加多目标综合评分并在调优结果返回最佳分数与步数`

### Phase 2.5-2（自适应步长与振荡抑制）✅
- [x] 数值调参步长按误差区间自适应
- [x] 增加 gain 振荡检测并缩步
- [x] 补充相关单元测试

对应提交：
- `97a137f` — `feat: 实现调参自适应步长与振荡抑制并补充相关测试`

### Phase 2.5-3（最佳步回滚与早停）✅
- [x] 编排层维护最佳 checkpoint（`best_step` / `best_score` / `best_profile`）
- [x] 支持连续无改进早停（`early_stop_no_improve`）
- [x] 支持达标后稳定波动早停（`early_stop_good_stable`）
- [x] 结束时自动回滚到最佳步（`rollback_to_best` action）
- [x] API 返回新增 `stop_reason`，便于前端展示与回归统计

对应提交：
- `b1b197d` — `feat: 实现最佳步回滚与早停并在接口返回stop_reason`

### Phase 2.5-4（LLM 与数值层协同约束）✅
- [x] 新增工具名校验：非法工具名不执行，回退数值调参（`llm_invalid_tool_name`）
- [x] 新增工具参数白名单过滤：非法参数键剔除（`llm_invalid_tool_args`）
- [x] 保持参数最终归一化：严格受 `profile_optimizer.normalize_agent_profile` 约束
- [x] 补齐单测：非法工具名 / 非法参数键场景

对应提交：
- `194cb33` — `feat: 增加LLM工具名与参数校验并补充异常回退测试`

### P1-1（调音链路接口契约集中）✅
- [x] `audio_tune.py` 中响应组装改为调用 Builder，减少内联复杂字典拼装
- [x] 新增 `audio_agent/api/tune/response_builder.py`，统一 Agent/Direct 响应结构
- [x] 契约定义集中到 `audio_agent/api/tune/contracts.py`（风格目标、Prompt 关键词、默认请求参数）

对应提交：
- `bf235e2` — `refactor: centralize audio tune response assembly via builder`

### 文档与示例导航收敛（第一轮）✅
- [x] README 收敛为统一主入口（运行 + 阅读路径）
- [x] 新增 `docs/docs_and_examples_guide.md` 作为导航中枢
- [x] `getting-started.md` 聚焦最短可运行路径，减少重复
- [x] `development.md` 增补“文档去重规范 + 示例维护规范”
- [x] `project_structure.md` 增补文档/示例分层说明

---

## 待完成（下一步）

### Phase 2.6（开发者面板 AB 听感评测）🆕

目标：在开发者面板新增“Prompt 驱动的前后音频对比评测”能力，把 `prompt + before_audio + after_audio` 发送到 Gemini 2.5 Pro，让模型判断哪一个更符合需求，并输出结构化结论。

#### [P0] P2.6-1 新增后端评测接口（API）
- [ ] 新增路由：`POST /api/audio/ab_judge`（或等价命名）
- [ ] 入参：
  - `prompt`（用户希望调整到的目标描述）
  - `before_audio_base64`（调整前音频）
  - `after_audio_base64`（调整后音频）
  - 可选：`mime_type`、`request_id`、`trace_id`
- [ ] 出参（稳定结构）：
  - `ok`
  - `winner`（`before` / `after` / `tie`）
  - `confidence`（0~1）
  - `reason`
  - `scores`（例如 `{"before": 0.xx, "after": 0.xx}`）
  - `request_id`、`trace_id`
  - 失败时统一 `error.code/error.message`
- [ ] 统一超时、重试、错误码映射（网络失败/模型响应格式异常）

#### [P0] P2.6-2 Gemini 2.5 Pro 适配层
- [ ] 新增（或扩展）LLM 适配代码：封装 Gemini 2.5 Pro 调用
- [ ] 支持多模态消息体（文本 + 两段音频）
- [ ] 固化系统提示词，要求返回严格 JSON（winner/confidence/reason/scores）
- [ ] 非 JSON 返回时的回退解析与错误码（如 `ab_judge_parse_failed`）

#### [P1] P2.6-3 开发者面板 UI
- [ ] 在 `frontend/developer.html` 增加“AB 评测”区域
- [ ] 新增表单项：
  - Prompt 输入框
  - 调整前音频文件上传
  - 调整后音频文件上传
  - 可选 API Key
- [ ] 新增前端脚本逻辑：
  - 转 base64 并调用后端评测接口
  - 展示 winner / confidence / reason / scores
  - 状态样式（ok/warn/error）和开发日志输出

#### [P1] P2.6-4 事件与可观测性
- [ ] 新增事件：
  - `ab_judge_started`
  - `ab_judge_completed`
- [ ] payload 包含 request_id/trace_id、winner、confidence、错误码（如有）
- [ ] 前端开发日志面板输出关键阶段（请求发起、响应、解析结果）

#### [P1] P2.6-5 测试与回归
- [ ] API 单测：
  - 正常返回 winner=after
  - tie 分支
  - 上游 HTTP 错误
  - 非 JSON/坏 JSON 回退
- [ ] 前端逻辑最小测试（或集成断言）：
  - 表单校验
  - 响应渲染关键字段
- [ ] 文档更新：
  - `docs/audio_tune.md`（新增 AB 评测接口说明）
  - `docs/error_codes.md`（新增评测错误码）
  - `docs/event_schema.md`（新增评测事件）

---

### 文档与示例收敛（第二轮，新增）🆕

目标：继续降低阅读成本，减少“重复文档 + 示例过多”造成的维护负担。

#### [P0] D1 文档去重与权威来源固化
- [ ] 建立“文档权威来源映射表”（每个主题只保留一个主文档）
- [ ] 清理 README / getting-started / development 的重复段落
- [ ] 在重复信息处改为链接，不复制内容
- [ ] 为主要文档补充“适读对象”与“前置阅读”小节

#### [P0] D2 示例分层与归档落地
- [ ] 建立 `examples/legacy/`（或 `examples/experimental/`）并迁移低频示例
- [ ] 保留主目录“少量高频示例”（默认不超过 5 个）
- [ ] 为每个示例补齐“用途/输入/预期输出”头部说明
- [ ] README 仅暴露主入口与高频示例

#### [P1] D3 文档索引与导航一致性
- [ ] 将 `docs/docs_and_examples_guide.md` 纳入 MkDocs 导航
- [ ] 在 `docs/index.md` 增加“阅读路径”入口
- [ ] 补充断链检查（本地脚本或 CI 轻量检查）

#### [P1] D4 维护机制与门禁
- [ ] PR 模板增加“文档影响范围”必填项
- [ ] 对新增示例要求附最小运行命令
- [ ] 对新增文档要求写明“是否与现有文档重叠”
- [ ] 在 CI 中增加基础 docs build（mkdocs build）

---

### Phase 2.5 调音 Agent 精度优化（进行中）

#### [P2] P2.5-5 输入类型感知（speech/music/noise）
- [ ] 引入输入内容类型识别特征
- [ ] 针对不同类型切换调优策略权重
- [ ] 增加最小回归样例与断言

#### [P1] P2.5-6 离线评测集与 CI 门禁
- [ ] 建立最小离线评测集（speech/noisy/music）
- [ ] PR 自动 benchmark 与回归对比
- [ ] 门禁指标：
  1. score 不回退
  2. 平均收敛步数不显著上升
  3. 非 JSON 回退成功率达标

---

## Phase 3 & Phase 4（后续）

### [P1] ContextAwarePolicy 长期行为验证
- [ ] 长时行为验证（多 request_id 场景）
- [ ] 偏好记忆策略设计（如 Redis TTL）
