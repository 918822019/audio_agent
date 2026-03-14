# 待办项清单（精简）

## Phase 2（收尾）

- [P0] [ ] llm_adapter 模块级单测：覆盖 fenced JSON / direct JSON / text KV / 非 JSON 回退
- [P1] [ ] orchestrator 边界单测：停止条件、max_steps、min_step_ms、错误透传
- [P1] [ ] profile_optimizer 边界单测：步长边界、越界保护、normalize 行为

## Phase 2.5（调音 Agent 精度优化）

- [P1] [ ] P2.5-1 多目标评分函数（orchestrator）
- [P1] [ ] P2.5-3 最佳步回滚与早停（checkpoint）
- [P2] [ ] P2.5-2 自适应步长与振荡抑制
- [P2] [ ] P2.5-4 LLM 与数值层协同约束（sanitize / 上下限 / 步长上限）
- [P2] [ ] P2.5-5 输入类型感知（speech/music/noise）
- [P2] [ ] P2.5-6 离线评测集与回归护栏（最小评测集 + CI 集成）

## Phase 3（策略增强）

- [P1] [ ] 在灰度环境中验证 ContextAwarePolicy 的长期行为
- [P2] [ ] 补充 ContextAwarePolicy 的历史存储/截断与归档策略

## Phase 4（测试与回归护栏）

- [P0] [ ] audio_tune 非 JSON 回退的边界断言（集成测试）
- [P1] [ ] 发布前全量测试计划与自动化（脚本 + CI gates）
- [P1] [ ] 将关键回归指标纳入 CI 门禁（fit 比例 / 平均迭代步数 / 振荡率）
