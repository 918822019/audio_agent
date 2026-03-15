# 降复杂度重构计划：两周执行方案 (低风险/不改核心行为)

**当前时间**: 2026-03-15  
**目标**: 降低代码认知负担，提升可维护性，保持现有接口契约与核心业务逻辑不变。  
**最近更新**: 2026-03-15（已确认 P1-1 完成）

---

## 1. 是否需要立即代码改动？

**结论**: **是（P0-1 / P0-2 / P0-3 / P1-1 已完成）**。  
本轮已完成后端入口瘦身（路由聚合）、前端公共函数去重、开发主文档入口统一，以及调音链路响应组装与契约集中，行为保持不变。

---

## 2. 进度状态总览

- [x] P0-1 后端入口瘦身（路由拆分）
- [x] P0-2 前端公共函数去重（已完成，commit: `7051c6e`）
- [x] P0-3 单一“开发主文档入口”
- [x] P1-1 调音链路接口契约集中
- [ ] P1-2 测试分层重组
- [ ] P1-3 开发运行入口统一

---

## 3. 已完成事项：P0-1 后端入口瘦身

### 3.1 变更目标
将 `audio_agent/api/server.py` 中路由注册逻辑抽离为统一聚合入口，降低主入口文件复杂度并提升可维护性。

### 3.2 已落地文件清单

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **新增** | `audio_agent/api/routes/__init__.py` | 新增统一路由注册函数 `include_all_routers(app)`，集中挂载 API 路由 |
| **修改** | `audio_agent/api/server.py` | 移除分散路由 include，改为调用 `include_all_routers(app)`，保留 WS 与静态资源挂载 |
| **文档更新** | `docs/plan.md` | 标记 P0-1 完成并记录变更状态 |

### 3.3 完成判定（DoD）
- 路由注册从 `server.py` 下沉到统一聚合文件；
- 对外 API 路径不变（兼容前端与测试）；
- WebSocket 与静态资源挂载行为不变；
- 主入口文件职责更聚焦：应用初始化 + 中间件 + WS + 静态挂载。

### 3.4 风险与兼容性
- 风险低：主要为组织结构调整，不改变业务处理函数；
- 路由前缀与路径保持一致（`/api/*`）；
- 回归重点：API 契约测试、WS 连通性、首页静态资源加载。

### 3.5 验收建议（手测清单）
1. 启动后访问 `/`，确认前端首页正常打开。  
2. 访问 `/api/health`，确认返回 `ok=true`。  
3. 执行一个已存在 API（如 `/api/audio/tune`），确认行为不变。  
4. 连接 `/ws/agent`，确认事件链路正常。  
5. 跑 `pytest -q`，确认现有回归测试通过。  

---

## 4. 已完成事项：P0-2 前端公共函数去重

### 4.1 变更目标
将多个前端文件中重复出现的 UI/工具函数收敛到统一模块，减少重复代码与维护成本。

### 4.2 已落地文件清单

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **新增** | `frontend/ui_helpers.js` | 新增统一前端帮助函数：`setBtnLoading`, `setResultState`, `parseMaybeJSONResponse`, `toInt`, `setText`, `escapeHtml` |
| **修改** | `frontend/actions.js` | 移除本地重复实现，改为调用 `UIHelpers` |
| **修改** | `frontend/tuning.js` | 移除本地重复实现，改为调用 `UIHelpers` |
| **修改** | `frontend/live_control.js` | 移除本地 `setBtnLoading`，改为调用 `UIHelpers` |
| **修改** | `frontend/user_control.js` | 移除本地重复 UI 函数，改为调用 `UIHelpers` |
| **修改** | `frontend/audio_tune.js` | 移除本地重复实现（按钮/loading/result/html escape），改为调用 `UIHelpers` |
| **修改** | `frontend/developer.html` | 增加 `/static/ui_helpers.js` 引用，并保证在业务脚本前加载 |
| **修改** | `frontend/user.html` | 增加 `/static/ui_helpers.js` 引用，并保证在业务脚本前加载 |
| **文档更新** | `docs/plan.md` | 标记 P0-2 完成并记录变更状态 |

### 4.3 完成判定（DoD）
- 公共函数完成统一抽取，前端重复实现显著减少；
- 两个主要页面已接入并验证加载顺序；
- 不涉及后端接口契约变更；
- 已完成代码提交：`7051c6e`（`refactor: extract shared UI helpers and update P0-2 docs`）。

### 4.4 风险与兼容性
- 兼容性风险低：仅提取公共函数，不改接口、不改后端契约。
- 加载顺序已处理：`ui_helpers.js` 在依赖它的脚本之前引入。
- 样式状态 class（`result-ok/warn/error`）与既有逻辑一致。

### 4.5 验收建议（手测清单）
1. 打开开发者页，验证动作执行/批量执行按钮 loading 状态正常。  
2. 验证执行结果高亮状态（成功/警告/失败）正确。  
3. 打开使用者页，验证虚拟预览/真实麦克风按钮 loading 状态正常。  
4. 验证音频调优上传流程中错误信息与 HTML 转义显示正常。  
5. 验证直播启动/停止按钮 loading 与状态刷新正常。  
6. 检查控制台无 `UIHelpers is undefined` 报错。

---

## 5. 已完成事项：P0-3 单一“开发主文档入口”

### 5.1 变更目标
在 `README.md` 建立统一文档导航入口，减少“文档散落、多入口跳转成本高”的问题；并在核心文档之间补齐互链，形成“总览 -> 契约 -> 专项 -> 计划”可闭环路径。

### 5.2 已落地文件清单

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **修改** | `README.md` | 新增 **Architecture & Docs（开发文档总入口）** 分层导航（架构、契约、领域、计划） |
| **修改** | `docs/agent_architecture_and_plan.md` | 明确“仅架构说明”，补充与 plan 系列文档的职责分工与链接 |
| **修改** | `docs/audio_tune.md` | 增加“关联文档”小节，链接事件与错误契约 |
| **修改** | `docs/error_codes.md` | 增加“与事件文档的关系”小节，强调契约边界与联动 |
| **修改** | `docs/event_schema.md` | 增加“关联文档”小节，补齐与 audio_tune/error_codes/architecture 的互链 |
| **文档更新** | `docs/plan.md` | 标记 P0-3 完成并记录变更状态 |

### 5.3 完成判定（DoD）
- README 出现清晰单一入口，覆盖核心开发阅读路径；
- 架构/事件/错误/调音文档形成双向或环形链接；
- 不改任何 API 路径与返回结构，不影响现有测试；
- 新同学可按 README 在 10 分钟内定位“架构、契约、计划”三类文档。

### 5.4 风险与兼容性
- 风险极低：仅文档组织与链接增强；
- 不涉及代码逻辑变更；
- 不涉及前后端接口契约变更。

### 5.5 验收建议（手测清单）
1. 从 `README.md` 进入，确认能一步跳转到：
   - 架构文档
   - 事件契约
   - 错误码契约
   - 调音接口文档
   - 计划文档（completed/pending/plan）  
2. 检查上述文档内“关联文档/执行进度”链接均可互跳。  
3. 随机让一位未参与本项目同学按 README 导航，验证其能快速定位调试所需文档。  

---

## 6. 已完成事项：P1-1 调音链路接口契约集中

### 6.1 变更目标
将 `/api/audio/tune` 的响应组装与契约定义从路由实现中下沉，减少 `audio_tune.py` 复杂度，降低重复拼装与字段漂移风险。

### 6.2 已落地文件清单

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **修改** | `audio_agent/api/audio_tune.py` | 移除复杂响应字典组装逻辑，改为调用 builder 构建 Agent/Direct 返回 |
| **新增** | `audio_agent/api/tune/response_builder.py` | 统一构建 Agent 模式与 Direct fallback 模式的响应数据结构 |
| **新增/完善** | `audio_agent/api/tune/contracts.py` | 集中风格目标、Prompt 关键词契约与默认请求参数定义 |
| **文档更新** | `docs/plan.md` | 标记 P1-1 完成并记录变更状态 |

### 6.3 完成判定（DoD）
- `/api/audio/tune` 返回结构由专用 builder 统一输出；
- Agent 与 Direct fallback 响应结构集中维护，减少路由内联字典拼装；
- 风格目标与 Prompt 解析基础契约集中到 `contracts.py`；
- 对外 API 字段保持兼容（不改变路径与核心返回语义）。

### 6.4 风险与兼容性
- 风险低：以“结构重构”为主，不改核心调音行为；
- 兼容性关注点：`audio_base64`、`history/actions`、`evaluation`、`request/prompt` 等字段应保持稳定；
- 回归重点：`tests/test_audio_tune_upload_api.py`、`tests/test_phase4_api_contract_snapshot.py` 等契约测试。

### 6.5 验收建议（手测清单）
1. 上传音频调用 `/api/audio/tune`，确认 Agent 模式正常返回完整结构。  
2. 构造 agent 异常触发 direct fallback，确认 fallback 响应结构稳定。  
3. 校验 `request_id/trace_id` 透传是否保持一致。  
4. 检查前端音频调优页面渲染是否无回归。  
5. 执行调音相关测试集，确认通过。  

---

## 7. 后续建议（下一步）

### 优先执行：P1-2 测试分层重组
把 unit / integration / contract 测试目录与 marker 进一步固化，减少“单测与链路测试混跑”导致的回归噪声。

### 建议执行顺序
1. 先做 P1-2（测试分层重组）  
2. 再推进 P1-3（开发运行入口统一）
