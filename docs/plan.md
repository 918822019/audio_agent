# 降复杂度重构计划：两周执行方案 (低风险/不改核心行为)

**当前时间**: 2026-03-15
**目标**: 降低代码认知负担，提升可维护性，保持现有接口契约与核心业务逻辑不变。

---

## 1. 是否需要立即代码改动？

**结论**: **否**。
当前阶段为**规划与确认期**。本回复旨在明确改动范围、文件清单及执行顺序。待您确认方案后，我将分批次输出具体的代码实现。

---

## 2. 降复杂度执行计划 (P0 -> P1)

### 🚀 P0 阶段：快速瘦身与去重 (预计 3-4 天)
*目标：解决最痛的“大文件”和“重复代码”问题，风险最低，收益立竿见影。*

#### P0-1: 后端入口瘦身 (路由拆分)
**策略**: 将 `audio_agent/api/server.py` 中的路由定义剥离至独立模块，仅保留 App 初始化与注册逻辑。
**风险等级**: ⭐ (极低，仅移动代码块)

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **修改** | `audio_agent/api/server.py` | 移除具体路由函数，保留 `FastAPI()` 实例化及 `app.include_router()` 调用。 |
| **新增** | `audio_agent/api/routes/lifecycle.py` | 迁移系统生命周期、健康检查相关路由。 |
| **新增** | `audio_agent/api/routes/decision.py` | 迁移决策逻辑相关路由。 |
| **新增** | `audio_agent/api/routes/hardware.py` | 迁移硬件控制相关路由。 |
| **新增** | `audio_agent/api/routes/style.py` | 迁移风格设置相关路由。 |
| **新增** | `audio_agent/api/routes/live_control.py` | 迁移实时控制相关路由。 |
| **新增** | `audio_agent/api/routes/audio_ab_judge.py` | 迁移 AB 测试评判相关路由。 |
| **可选新增** | `audio_agent/api/state.py` | (建议) 集中管理全局状态、错误码常量，减少循环导入。 |

#### P0-2: 前端公共函数去重
**策略**: 抽取 `actions.js`, `tuning.js` 等文件中重复的 UI 交互逻辑至统一 Helper 文件。
**风险等级**: ⭐ (低，需确保引用顺序正确)

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **新增** | `frontend/ui_helpers.js` | 封装 `setBtnLoading`, `setResultState`, `parseMaybeJSONResponse`, Toast 通知等。 |
| **修改** | `frontend/actions.js` | 移除重复函数，引入 `ui_helpers.js`。 |
| **修改** | `frontend/tuning.js` | 移除重复函数，引入 `ui_helpers.js`。 |
| **修改** | `frontend/live_control.js` | 移除重复函数，引入 `ui_helpers.js`。 |
| **修改** | `frontend/user_control.js` | 移除重复函数，引入 `ui_helpers.js`。 |
| **修改** | `frontend/audio_tune.js` | 移除重复函数，引入 `ui_helpers.js`。 |
| **修改** | `frontend/developer.html` | 在 `<script>` 标签中优先引入 `ui_helpers.js`。 |
| **修改** | `frontend/user.html` | 在 `<script>` 标签中优先引入 `ui_helpers.js`。 |

#### P0-3: 单一“开发主文档入口”
**策略**: 优化 README，建立清晰的文档导航索引。
**风险等级**: ⭐ (无代码风险)

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **修改** | `README.md` | 新增 "Architecture & Docs" 章节，链接至下方文档。 |
| **修订** | `docs/agent_architecture_and_plan.md` | 确保架构图与当前计划一致。 |
| **修订** | `docs/audio_tune.md` | 补充调音链路说明。 |
| **修订** | `docs/event_schema.md` | 检查事件定义准确性。 |
| **修订** | `docs/error_codes.md` | 同步最新错误码。 |

---

### 🏗️ P1 阶段：结构深化与规范 (预计 5-7 天)
*目标：在 P0 基础上进一步收敛接口契约，优化测试结构与启动体验。*

#### P1-1: 调音链路接口契约集中
**策略**: 让 `audio_tune.py` 变薄，将响应组装逻辑下沉至专用 Builder。

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **修改** | `audio_agent/api/audio_tune.py` | 移除复杂的字典组装逻辑，调用 Builder。 |
| **新增** | `audio_agent/api/tune/response_builder.py` | 统一构建 Agent/Direct 模式的响应数据结构。 |
| **可选新增** | `audio_agent/api/tune/contracts.py` | 定义 Pydantic 模型或 TypedDict，明确输入输出约束。 |

#### P1-2: 测试分层重组
**策略**: 按业务域重组测试目录，提升定位效率。

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **移动** | `tests/api/`, `tests/decision/`, `tests/tune/`... | 将原有扁平测试文件移入对应子目录。 |
| **修改** | `tests/conftest.py` | 调整 fixture 路径引用，确保兼容性。 |
| **检查** | `.github/workflows/ci.yml` | 确认 pytest 递归配置是否无需改动 (通常无需)。 |

#### P1-3: 开发运行入口统一
**策略**: 消除“不知道跑哪个脚本”的困惑。

| 操作类型 | 文件路径 | 说明 |
| :--- | :--- | :--- |
| **推荐** | `examples/run_backend.py` | 作为唯一推荐的 backend 启动入口。 |
| **修订** | `README.md` | 明确标注 `run_app.py`, `serve_frontend.py` 的特定用途 (如调试/演示)。 |
| **清理** | `examples/*.py` | (可选) 归档或删除过时的 demo 脚本。 |

---

## 3. 下一步推进建议

为了以最小风险快速见效，建议**立即启动 P0-1 和 P0-2**。

### 推荐的首批 PR 范围 (Minimal Viable Refactor)
*   **文件数量**: 约 8-10 个 (2 改 + 6 新 + 2 引用调整)
*   **预计耗时**: 1 天内可完成代码生成、自测与合并。
*   **核心价值**: 后端主文件行数减少 60%+，前端重复代码消除。

### 如果您同意，我将在下一条消息中输出：
1.  **后端部分**:
    *   重构后的 `audio_agent/api/server.py` (精简版)
    *   完整的 `audio_agent/api/routes/{lifecycle, decision, hardware, style, live_control, audio_ab_judge}.py` 代码。
2.  **前端部分**:
    *   全新的 `frontend/ui_helpers.js`
    *   `frontend/developer.html` 和 `frontend/user.html` 的 script 引用修改片段。
    *   (可选) 展示一个 `actions.js` 的修改示例，演示如何替换旧函数。

**请确认是否按此计划开始执行？**