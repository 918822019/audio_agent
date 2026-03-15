## Agent 消息与事件说明

本文档描述当前代码库中 Agent（由 `create_application` 构造的 `Application` + `DecisionEngine`）的运行要点，重点说明：Agent 接收的消息（HTTP API）、Agent 触发/广播的事件（WebSocket 通知）以及常见的示例请求/响应格式。

**快速概览**

- Agent 由 [audio_agent.app.bootstrap.create_application](audio_agent/app/bootstrap.py#L55) 构造，决策引擎使用 `ActionExecutor`，如果创建时传入 `action_notifier`（在 API server 中为 `audio_agent.api.events.notify`），则每次动作执行会发送一个通知事件。
- 前端可通过 HTTP REST 接口与 Agent 交互，也可以通过 WebSocket 订阅事件流（路径 `/ws/agent`）。

**如何订阅事件（WebSocket）**

- 连接地址：`ws://<host>/ws/agent`（例如 `ws://127.0.0.1:9000/ws/agent`）
- 行为：服务器只接收并忽略客户端消息，客户端只需建立连接并等待 JSON 事件。
- 事件广播实现：见 [audio_agent/api/events.py](audio_agent/api/events.py#L1)。

事件示例：

```json
{
  "type": "action_executed",
  "action": {
    "name": "auto_adjust_mic_profile",
    "params": {
      /* ... */
    }
  }
}
```

事件含义：`type` 字段表示事件类型；目前决策/执行器会广播 `action_executed`，其 `action` 包含 `name` 和 `params`。

注意：事件广播来源为 `ActionExecutor`（[audio_agent/decision/actions.py](audio_agent/decision/actions.py#L1)），当 `execute()` 被调用时会触发广播。

---

HTTP 接口（可被认为是 Agent 接收的“消息”）

下面列出项目中主要的 HTTP 路径、方法、期望的请求体字段与响应要点（基于当前实现）。

- `POST /api/start`
  - 用途：启动 Agent（打开硬件流、初始化）。
  - 请求体：无或空 JSON。
  - 响应：`{"status": "running"}` 或 `{"error": "..."}`。

- `POST /api/stop`
  - 用途：停止 Agent（关闭硬件流）。
  - 响应：`{"status": "stopped"}` 或 `{"error": "..."}`。

- `GET /api/status`
  - 用途：查询当前状态（running/stopped）。
  - 响应：`{"status": "running"}`。

- `GET /api/health`
  - 用途：健康检查。
  - 响应：`{"ok": true}`。

- `GET /api/backend`
  - 用途：查询后端模式与虚拟配置。
  - 响应包含 `mode`, `status`, `backend_class`, `virtual_config` 等字段。

- `POST /api/backend/select`
  - 用途：切换后端模式（`auto` 或 `virtual`）。
  - 请求体示例：`{"mode": "virtual", "virtual_config": {"amplitude":0.1}}`
  - 响应：与 `GET /api/backend` 相同的状态结构或错误。

- 风格相关：
  - `GET /api/styles`：返回可用风格预设（id、name、description、virtual_config、tuning）。
  - `POST /api/styles/virtual_preview`：使用虚拟后端运行一次预览并返回 `preview`（包含 `summary`、`iterations`）与 `evaluation`。
  - `POST /api/styles/auto_tune` / `POST /api/styles/auto_tune_by_prompt`：对虚拟后端执行自动调优流程，返回 `history`、`final_config` 等。

- 硬件与麦克风相关：
  - `GET /api/hardware`：返回硬件 probe 信息与诊断。
  - `POST /api/hardware/virtual_test`：在 virtual backend 上运行一次测试（payload 支持 `waveform`,`amplitude`,`freq`,`sweep_end` 以及采样参数）。
  - `POST /api/hardware/mic_test`：对真实麦克风做短时采样并返回 `summary` 与 `iterations`。
  - `GET /api/hardware/mic_profile`：获取当前的 mic tuning profile。
  - `POST /api/hardware/mic_auto_tune` / `..._by_prompt` / `..._from_wav`：对真实麦克风或 WAV 文件做自动调优，返回 `history`、`tuning_profile`、`evaluation` 等。
  - `POST /api/hardware/preflight`：运行一系列检查（设备探测、采样、级别检查），返回 `checks`、`ready` 布尔、`advice`。

- 决策相关：
  - `GET /api/decision/capabilities`：返回决策引擎的能力字典。
  - `GET /api/decision/hw_info`：返回决策引擎缓存的 `hw_info`（probe 结果）。
  - `GET /api/decision/actions`：返回 `ActionExecutor` 的历史记录（已执行动作列表）。
  - `POST /api/decision/execute`：手动执行动作（接受 JSON action: `{"name":"...","params":{...}}`），响应包含执行结果与动作名/参数，并且会触发 `action_executed` 事件广播。

- 日志接口：
  - `GET /api/logs?limit=200`：返回内存中的最近日志条目。
  - `POST /api/logs/clear`：清空日志缓存。

---

事件与消息交互要点（总结）

- 触发点：Agent 的动作通常由决策引擎（`DecisionEngine`）根据规则/策略产生，或由 API（`/api/decision/execute`）手动触发。
- 广播：动作执行通过 `ActionExecutor.execute()` 记录并（若配置了通知器）广播一个 `action_executed` 事件到所有 WebSocket 客户端。
- 客户端订阅：通过连接 `/ws/agent` 并监听 JSON 消息即可接收事件流。
- 如果你需要额外的事件类型（如状态变更、预检结果推送等），建议在触发点调用 `audio_agent.api.events.notify({...})` 发送自定义事件（确保事件为 JSON 可序列化）。

---

参考实现位置：

- API 与路由：[audio_agent/api/server.py](audio_agent/api/server.py)
- 事件广播：[audio_agent/api/events.py](audio_agent/api/events.py)
- 决策引擎：[audio_agent/decision/engine.py](audio_agent/decision/engine.py)
- 动作执行与通知：[audio_agent/decision/actions.py](audio_agent/decision/actions.py)

如果你希望我把这份文档加入项目导航（例如在 README 中添加链接）或补充示例请求（curl/JS WebSocket 客户端），我可以继续添加。

## 如何判断当前音频是否符合 Prompt 要求

下面把判断流程拆成可理解的步骤（可直接在前端或后端实现）：

1. 解析 Prompt → 得到候选风格

- 使用 `_style_from_prompt` 将自然语言 `prompt` 映射为 `style_id`、`confidence` 与命中关键词。
- 参考代码：[audio_agent/api/server.py](audio_agent/api/server.py#L1)

2. 选择测量路径（虚拟预览或真实采样）

- 若想快速对比目标音色，使用虚拟后端：调用 `POST /api/styles/virtual_preview` 得到 `preview` 与 `evaluation`。
- 若要评估真实麦克风链路，调用 `POST /api/hardware/mic_test` 或 `POST /api/hardware/mic_auto_tune*` 获取真实采样数据。

3. 提取与投影特征

- 从采样结果中读取 `summary`（avg_rms_db、avg_peak_db）和 `iterations`（频段能量 bands_db）。
- 使用 `_project_mic_features` 将原始特征结合当前 mic profile 投影为预计上线后的特征（presence、warmth、dynamic 等）。

4. 评估匹配度

- 虚拟评估：`_evaluate_style_result(style_id, preview)` 返回 `fit`（good/warn/bad）与 `adjustments`。
- 真实麦克风评估：`_evaluate_mic_projection(style_id, projected)` 返回 `fit`、`score`、`adjustments` 与目标 `target`。
- 经验阈值：一般可把 `fit == "good"` 或 `score >= 70` 判为匹配；`50 <= score < 70` 为警告并给建议；`score < 50` 判为不匹配。

5. 输出建议或动作

- 如果不匹配，展示 `adjustments`（例如增益调整、EQ、压缩、降噪建议）。
- 可触发自动微调流程（`/api/styles/auto_tune`、`/api/hardware/mic_auto_tune`），系统会在多步中尝试调整并保存 `history`。

6. 交互细节建议

- 当 `confidence` 较低（例如 < 0.4）时，在 UI 上提示用户确认候选风格或选择备选项再执行自动调优。
- 在前端显示 `preview.summary`、`projected_features` 与 `evaluation.adjustments`，并提供“一键应用”或“仅建议”两种模式。

示例调用（快速复现）：

虚拟预览：

```bash
curl -sS -X POST http://127.0.0.1:9000/api/styles/virtual_preview \
  -H 'Content-Type: application/json' \
  -d '{"style_id":"clear_bright","samplerate":48000,"frames_per_block":4800,"loops":5}' | jq .
```

按 Prompt 自动选择并评估真实麦克风：

```bash
curl -sS -X POST http://127.0.0.1:9000/api/hardware/mic_auto_tune_by_prompt \
  -H 'Content-Type: application/json' \
  -d '{"prompt":"我想要清晰通透、强调咬字","loops":3,"frames_per_block":1024}' | jq .
```

关键实现参考：

- Prompt 映射：`_style_from_prompt`（[audio_agent/api/server.py](audio_agent/api/server.py#L1)）
- 测量：`_run_virtual_test`, `_run_mic_test`（[audio_agent/api/server.py](audio_agent/api/server.py#L1)）
- 投影与评估：`_project_mic_features`, `_evaluate_mic_projection`, `_evaluate_style_result`（[audio_agent/api/server.py](audio_agent/api/server.py#L1)）

如果你希望我把这些评估结果以可视化组件（例如雷达图或增益建議面板）加到前端的 [frontend/control.html](frontend/control.html#L1) 上，我可以继续实现并把交互和示例按钮加入 UI。

## 架构与消息流图

下面是系统主要组件与消息流的示意图（Mermaid）：

```mermaid
%%{init: {"themeVariables": {"fontSize": "16px"}}}%%
flowchart TB
  前端["前端 (UI)"]
  API服务器["API 服务器 (/api/*)"]
  WebSocket节点["WebSocket (/ws/agent)"]
  控制器["应用 / 控制器"]
  决策引擎["决策引擎"]
  执行器["动作执行器"]
  事件广播["事件广播 (notify)"]
  硬件["硬件后端\n(真实 / 虚拟)"]
  分析["分析 / 指标采集"]

  前端 -->|HTTP 调用 /api/...| API服务器
  前端 -->|建立 WS 连接| WebSocket节点

  API服务器 -->|创建应用| 控制器
  API服务器 -->|POST /api/decision/execute| 执行器
  API服务器 -->|/api/hardware/mic_test、/api/hardware/virtual_test| 硬件
  API服务器 -->|/api/styles/virtual_preview、auto_tune| 硬件

  控制器 -->|探测 / 打开流| 硬件
  硬件 -->|音频样本| 分析
  分析 -->|指标| 决策引擎

  决策引擎 -->|选择动作| 执行器
  执行器 -->|记录历史| 控制器
  执行器 -->|通知| 事件广播
  事件广播 -->|广播 JSON| WebSocket节点

  classDef comp fill:#f8fafc,stroke:#cbd5e1;
  class 前端,API服务器,WebSocket节点,控制器,决策引擎,执行器,事件广播,硬件,分析 comp;
```

## 决策 Agent 与调音 Agent 的关系图

下面这张图专门用于区分“决策 Agent”与“调音 Agent”的职责边界：

```mermaid
flowchart LR
  UI["前端/调用方"] --> API["API 编排层"]

  subgraph TuneAgent["调音 Agent（业务优化闭环）"]
    T1["提取特征\n(rms/peak/bands)"]
    T2["评估偏差\n(目标风格/目标响度)"]
    T3["生成调参动作\n(LLM 或 数值策略)"]
    T4["更新 profile 并迭代"]
    T1 --> T2 --> T3 --> T4 --> T1
  end

  subgraph DecisionAgent["决策 Agent（执行治理中枢）"]
    D1["RuleSet 产出候选动作"]
    D2["Policy 选择动作"]
    D3["ActionExecutor 执行动作"]
    D4["治理能力\n幂等/重试/超时/熔断"]
    D5["审计与事件\nrequest_id/trace_id/ws"]
    D1 --> D2 --> D3 --> D4 --> D5
  end

  API --> TuneAgent
  API --> DecisionAgent
  TuneAgent -->|需要执行动作时| DecisionAgent
  DecisionAgent -->|执行结果/事件| API
```
