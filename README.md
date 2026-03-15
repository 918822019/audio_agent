# 开发运行入口（P1-3 已完成）

当前项目已统一开发启动方式，避免“多个入口并存”导致的新同学上手成本和维护歧义。

## 1. 唯一推荐启动入口（Backend + Frontend）

```bash
python examples/run_backend.py
```

启动后访问：

- `http://127.0.0.1:9000/`

说明：

- `audio_agent.api.server` 已挂载 API 与前端静态资源；
- 日常开发、联调、回归验证统一使用此入口。

---

## 2. 其它脚本的定位（非默认入口）

以下脚本保留，但仅用于特定用途：

- `examples/run_app.py`
  - 用途：最小 Application 生命周期演示（`start/stop`）
  - 不用于完整 API/前端联调
- `examples/serve_frontend.py`
  - 用途：仅静态页面预览
  - 不包含后端 API 能力，适合纯前端样式调试

---

## 3. examples 可选清理（已执行）

为降低新同学认知负担，历史 demo 脚本已从 `examples/` 主目录归档到：

- `examples/legacy/`

归档脚本包含（如）：

- `examples/analyze_demo.py`
- `examples/analyze_live.py`
- `examples/analyze_usage.py`
- `examples/decision_demo.py`
- `examples/list_devices.py`
- `examples/macos_integration_test.py`
- `examples/run_mic_realtime.py`
- `examples/run_virtual_realtime.py`
- `examples/stream_demo.py`
- `examples/ab_judge_real_call.py`
- `examples/run_macos_integration.sh`

建议：

- 日常开发只关注 `examples/run_backend.py`
- 若需要历史样例或专项调试，再进入 `examples/legacy/` 查找

---

## 4. tests 分层说明（P1-2）

当前已完成“可执行分层”：

- 逻辑分层：通过 `pytest marker`
- 物理分层：通过目录 `tests/unit` / `tests/integration` / `tests/contract`

> 说明：历史测试可暂时保留在 `tests/` 根目录；它们会由 `conftest.py` 自动分类到对应 marker。后续可逐步迁移到分层目录。

### 4.1 分层定义

- **unit**
  - 纯函数/模块级测试
  - 尽量不依赖外部网络、真实硬件、全局状态
- **integration**
  - 跨模块链路测试（例如 API + orchestrator + adapter）
  - 可使用 `TestClient` / `monkeypatch`
- **contract**
  - 对外结构契约测试（字段稳定、错误结构稳定、快照语义）

### 4.2 目录分层（已启用）

- `tests/unit/`
- `tests/integration/`
- `tests/contract/`

目录优先级高于文件名推断：  
若测试文件位于上述目录，将直接赋予对应层级 marker。

### 4.3 自动打标规则

在 `tests/conftest.py` 中通过 `pytest_collection_modifyitems` 自动按“目录 + 文件名”打 marker：

- 目录命中：
  - `tests/contract/**` -> `contract`
  - `tests/integration/**` -> `integration`
  - `tests/unit/**` -> `unit`
- 文件名兜底：
  - 含 `contract`/`snapshot` -> `contract`
  - 含 `integration`/`_smoke`/`ws_` -> `integration`
  - 其余 -> `unit`
- 同时追加领域标签：
  - `api / decision / tune / hardware / events / style`

### 4.4 常用运行方式

#### 4.4.1 全量
```bash
pytest -q
```

#### 4.4.2 仅 unit
```bash
pytest -q -m unit
```

#### 4.4.3 仅 integration
```bash
pytest -q -m integration
```

#### 4.4.4 仅 contract
```bash
pytest -q -m contract
```

#### 4.4.5 组合筛选
```bash
pytest -q -m "tune and unit"
pytest -q -m "api and contract"
pytest -q -m "decision and not integration"
```

### 4.5 迁移建议（下一步）

1. 逐步把 `tests/*.py` 迁移到物理分层目录（每次小批量）  
2. 每批迁移后跑一遍 `pytest -q` 与关键 marker 子集  
3. 后续可新增 `slow` marker 并在 CI 里分阶段执行
