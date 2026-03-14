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

---

## 待完成（下一步）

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
