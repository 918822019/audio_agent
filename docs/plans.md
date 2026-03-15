# 计划总览（已完成 与 待办）

本文档合并自 `plan_completed.md` 与 `plan_pending.md`，用于集中展示已完成里程碑与当前待办，便于阅读与维护。

---

## 已完成项总览

（以下内容摘自原 `plan_completed.md`，保留重要里程碑与重构记录）

- Phase 1（已完成）
  - 统一事件结构、执行器事件与审计字段稳定化
  - `/api/audio/tune` 与决策事件链路的 request_id/trace_id 贯通

- Phase 2（已完成项）
  - 调音链路模块拆分：`contracts` / `profile_optimizer` / `llm_adapter` / `orchestrator` / `tools` / `prompt_parser`
  - `audio_tune.py` 精简为路由编排 + fallback

- Phase 2.5（已完成）
  - 多目标综合评分、自适应步长、最佳步回滚与 LLM 白名单约束

- Phase 3、Phase 4 已完成若干治理与测试覆盖（详见历史提交记录）

---

## 近期待完成（汇总自原 `plan_pending.md`）

- P1-2 测试分层重组：迁移根目录遗留测试、固化 pytest marker、更新 CI 分层运行。
- P1-3 统一开发运行入口：确认 `examples/run_backend.py` 为主入口并归档冗余脚本。

### Phase 2.6（开发者面板 AB 听感评测）

- P0: 新增后端 AB 评测接口、Gemini 2.5 Pro 适配层、开发者面板 UI 与事件支持。
- P1: 完成测试覆盖与文档（API、错误码、事件）。

### 文档与示例收敛（下一轮）

- D1: 建立文档权威来源映射表并将重复内容收敛为链接。
- D2: 示例归档到 `examples/legacy/`，保留少量高频示例。
- D3: 在 CI 中加入 `mkdocs build` 断链检查。

---

## 参考与变更流程建议

- 修改文档时遵循：改权威文档 → 更新引用 → 补充计划记录。
- 所有文档重命名/删除操作应先备份到 `docs_backup/`（已自动完成）。
