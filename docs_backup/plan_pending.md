# 计划与待办

> 已完成项请查看 [plan_completed.md](plan_completed.md)。

---

## 近期待完成

### P1-2 测试分层重组 🔲

把 unit / integration / contract 测试目录与 marker 进一步固化，减少"单测与链路测试混跑"导致的回归噪声。

- [ ] 将根目录遗留测试文件迁移到 `tests/unit/`、`tests/integration/`、`tests/contract/` 分层目录
- [ ] 固化 pytest marker（`@pytest.mark.unit / integration / contract`）
- [ ] 更新 CI 分层运行配置

### P1-3 开发运行入口统一 🔲

- [ ] 统一 `examples/run_backend.py` 为唯一推荐启动入口
- [ ] 删除或归档冗余入口脚本

---

## Phase 2.6（开发者面板 AB 听感评测）🆕

目标：在开发者面板新增"Prompt 驱动的前后音频对比评测"能力，把 `prompt + before_audio + after_audio` 发送到 Gemini 2.5 Pro，让模型判断哪一个更符合需求，并输出结构化结论。

### [P0] P2.6-1 新增后端评测接口（API）
- [ ] 新增路由：`POST /api/audio/ab_judge`
- [ ] 入参：`prompt`、`before_audio_base64`、`after_audio_base64`、可选 `mime_type`、`request_id`、`trace_id`
- [ ] 出参：`ok`、`winner`（`before`/`after`/`tie`）、`confidence`（0~1）、`reason`、`scores`、`request_id`、`trace_id`
- [ ] 统一超时、重试、错误码映射

### [P0] P2.6-2 Gemini 2.5 Pro 适配层
- [ ] 封装 Gemini 2.5 Pro 调用，支持多模态消息体（文本 + 两段音频）
- [ ] 固化系统提示词，要求返回严格 JSON
- [ ] 非 JSON 返回时的回退解析与错误码（`ab_judge_parse_failed`）

### [P1] P2.6-3 开发者面板 UI
- [ ] 在 `frontend/developer.html` 增加"AB 评测"区域
- [ ] Prompt 输入框 + 调整前/后音频文件上传
- [ ] 展示 winner / confidence / reason / scores，状态样式（ok/warn/error）

### [P1] P2.6-4 事件与可观测性
- [ ] 新增事件：`ab_judge_started`、`ab_judge_completed`
- [ ] payload 包含 request_id/trace_id、winner、confidence、错误码（如有）

### [P1] P2.6-5 测试与回归
- [ ] API 单测：正常 / tie / 上游 HTTP 错误 / 非 JSON 回退
- [ ] 文档更新：`audio_tune.md`（AB 评测接口说明）、`error_codes.md`（新增错误码）、`event_schema.md`（新增事件）

---

## 文档与示例收敛（第二轮）🆕

### [P0] D1 文档去重与权威来源固化
- [ ] 建立"文档权威来源映射表"（每个主题只保留一个主文档）
- [ ] 清理 README / getting-started / development 的重复段落，改为链接
- [ ] 为主要文档补充"适读对象"与"前置阅读"小节

### [P0] D2 示例分层与归档落地
- [ ] 建立 `examples/legacy/` 并迁移低频示例
- [ ] 保留主目录"少量高频示例"（默认不超过 5 个）
- [ ] 为每个示例补齐"用途/输入/预期输出"头部说明

### [P1] D3 文档索引与导航一致性
- [ ] 将导航内容纳入 `docs/index.md`（统一入口）
- [ ] 补充断链检查（本地脚本或 CI 轻量检查）

### [P1] D4 维护机制与门禁
- [ ] PR 模板增加"文档影响范围"必填项
- [ ] 在 CI 中增加基础 docs build（`mkdocs build`）

---

## Phase 2.5 调音 Agent 精度优化（进行中）

### [P2] P2.5-5 输入类型感知（speech/music/noise）
- [ ] 引入输入内容类型识别特征
- [ ] 针对不同类型切换调优策略权重
- [ ] 增加最小回归样例与断言

### [P1] P2.5-6 离线评测集与 CI 门禁
- [ ] 建立最小离线评测集（speech/noisy/music）
- [ ] PR 自动 benchmark 与回归对比
- [ ] 门禁指标：score 不回退、平均收敛步数不显著上升、非 JSON 回退成功率达标

---

## Phase 3 & Phase 4（后续）

### [P1] ContextAwarePolicy 长期行为验证
- [ ] 长时行为验证（多 request_id 场景）
- [ ] 偏好记忆策略设计（如 Redis TTL）
