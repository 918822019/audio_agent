# 测试失败修复指南

本文档用于说明：如何复现当前失败、如何定位根因、以及建议的修复顺序。

## 1. 复现当前失败

在项目根目录执行：

```bash
pytest -q
```

当前基线结果（2026-03-16）：

- 通过：86
- 失败：41
- 跳过：3

失败主要集中在 `tests/integration/`，核心现象包括：

- `/api/audio/tune` 返回缺少 `mode` 字段（`KeyError: 'mode'`）
- `/api/audio/tune` 的 `prompt` 字段类型与测试预期不一致（预期 object，实际出现 string）
- 多个决策与风格调优接口返回 `404 Not Found`（例如 `/api/decision/execute`）
- `audio_agent.api.server` 缺少测试所需的符号（如 `_run_virtual_test`）

---

## 2. 根因分组（按优先级）

### P0：路由/接口未注册或路径变更

症状：`404 Not Found`（决策执行、风格调优、麦克风调优等）。

排查建议：

1. 检查 `audio_agent/api/server.py` 中 FastAPI app 是否 `include_router(...)` 了全部目标路由。
2. 对照以下目录确认路由文件存在且前缀一致：
   - `audio_agent/api/routes/`
3. 确认测试使用路径与服务实际路径一致（例如 `/api/decision/execute`）。

修复目标：

- 所有集成测试依赖的 API 都能命中路由，不再返回 404。

### P0：`/api/audio/tune` 响应契约漂移

症状：

- 缺少 `mode`
- `prompt` 结构不稳定（object/string 混用）

排查建议：

1. 检查实现：`audio_agent/api/audio_tune.py`
2. 检查返回构建逻辑：
   - `audio_agent/api/tune/response_builder.py`
   - `audio_agent/api/tune/orchestrator.py`
3. 统一输出 schema，至少保证测试依赖字段稳定：
   - `ok`（bool）
   - `mode`（string，当前预期 `agent`）
   - `prompt`（object，含 `parsed_style_id` 等）

修复目标：

- 上传调优相关用例恢复通过（`tests/integration/test_audio_tune_upload_api.py`）。

### P1：服务模块导出缺失

症状：测试 monkeypatch `audio_agent.api.server` 时，找不到 `_run_virtual_test`。

排查建议：

1. 搜索该符号是否改名或下沉到其它模块。
2. 若是重构导致移动，保留兼容导出（薄封装/别名）以维持测试契约。

修复目标：

- `test_style_auto_tune_api.py` 中 monkeypatch 目标可被定位。

---

## 3. 推荐修复顺序（最省时间）

1. 先修路由注册（消除 404 大头失败）
2. 再修 `/api/audio/tune` 返回结构（消除大量 KeyError/类型错误）
3. 最后补兼容导出（解决 monkeypatch 失败）
4. 每一步后只跑对应子集测试，最后再全量

建议命令：

```bash
pytest -q tests/integration/test_decision_governance_api.py
pytest -q tests/integration/test_style_auto_tune_api.py
pytest -q tests/integration/test_audio_tune_upload_api.py
pytest -q
```

---

## 4. 修复后验收标准

- 集成测试中不再出现 `404`（除非测试明确预期）
- `/api/audio/tune` 响应字段与类型稳定
- 全量测试恢复到全绿（允许平台相关 skip）

---

## 5. 常见修复误区

- 只在测试里改预期而不修真实 API 契约
- 仅补字段但未统一类型（例如 `prompt` 时而 string 时而 object）
- 新增路由但未挂到主 app

