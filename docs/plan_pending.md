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

---

## 待完成（下一步）

### Phase 2.5 调音 Agent 精度优化（进行中）

#### [P2] P2.5-4 LLM 与数值层协同约束（Sanitizer）
- [ ] LLM 参数越界强制钳制（严格走 AGENT_LIMITS）
- [ ] 工具名非法时安全回退到数值稳态逻辑
- [ ] 增加对应单测（异常工具名/越界输入）

---

## Phase 3 & Phase 4（后续）

### [P1] ContextAwarePolicy 长期行为验证
- [ ] 长时行为验证（多 request_id 场景）
- [ ] 偏好记忆策略设计（如 Redis TTL）

### [P1] P2.5-6 + Phase 4 离线评测集与 CI 门禁
- [ ] 建立最小离线评测集（speech/noisy/music）
- [ ] PR 自动 benchmark 与回归对比
- [ ] 门禁指标：
  1. score 不回退
  2. 平均收敛步数不显著上升
  3. 非 JSON 回退成功率达标
