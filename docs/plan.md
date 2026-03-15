# 降复杂度重构计划：两周执行方案 (低风险/不改核心行为)

**当前时间**: 2026-03-15
**目标**: 降低代码认知负担，提升可维护性，保持现有接口契约与核心业务逻辑不变。

---

## 1. 是否需要立即代码改动？

**结论**: **是（已完成 P0-2）**。  
本轮已完成前端公共函数去重，新增统一 Helper 并完成关键页面接入，行为保持不变。

---

## 2. 进度状态总览

- [ ] P0-1 后端入口瘦身（路由拆分）
- [x] P0-2 前端公共函数去重
- [ ] P0-3 单一“开发主文档入口”
- [ ] P1-1 调音链路接口契约集中
- [ ] P1-2 测试分层重组
- [ ] P1-3 开发运行入口统一

---

## 3. 已完成事项：P0-2 前端公共函数去重

### 3.1 变更目标
将多个前端文件中重复出现的 UI/工具函数收敛到统一模块，减少重复代码与维护成本。

### 3.2 已落地文件清单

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

### 3.3 风险与兼容性
- 兼容性风险低：仅提取公共函数，不改接口、不改后端契约。
- 加载顺序已处理：`ui_helpers.js` 在依赖它的脚本之前引入。
- 样式状态 class（`result-ok/warn/error`）与既有逻辑一致。

### 3.4 验收建议（手测清单）
1. 打开开发者页，验证动作执行/批量执行按钮 loading 状态正常。
2. 验证执行结果高亮状态（成功/警告/失败）正确。
3. 打开使用者页，验证虚拟预览/真实麦克风按钮 loading 状态正常。
4. 验证音频调优上传流程中错误信息与 HTML 转义显示正常。
5. 验证直播启动/停止按钮 loading 与状态刷新正常。
6. 检查控制台无 `UIHelpers is undefined` 报错。

---

## 4. 后续建议（下一步）

### 优先执行：P0-1 后端入口瘦身
继续按原计划推进 `audio_agent/api/server.py` 路由拆分，进一步降低主入口复杂度。

### 文档后续：P0-3
后续可补充 `README.md` 的文档索引入口，并同步架构文档目录导航。
