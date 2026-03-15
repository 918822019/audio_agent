# Tests 分层说明（P1-2）

本目录按“**逻辑分层 + marker**”组织与运行，不强制立即移动所有文件路径，先保证可执行分层，再逐步物理归档。

## 1. 分层定义

- **unit**
  - 纯函数/模块级测试
  - 尽量不依赖外部网络、真实硬件、全局状态
- **integration**
  - 跨模块链路测试（例如 API + orchestrator + adapter）
  - 可使用 TestClient / monkeypatch
- **contract**
  - 对外结构契约测试（字段稳定、错误结构稳定、快照语义）

## 2. 领域标签

- `api`：接口层
- `decision`：决策层
- `tune`：调优链路
- `hardware`：硬件后端
- `events`：事件/ws
- `style`：风格相关

## 3. 自动打标规则

在 `tests/conftest.py` 中通过 `pytest_collection_modifyitems` 自动按文件名打 marker（避免手工逐条加装饰器）：

- 文件名包含 `contract`/`snapshot` -> `contract`
- 文件名包含 `integration`/`_smoke`/`ws_` -> `integration`
- 其余默认 `unit`
- 同时按路径追加领域标签（`api/decision/tune/hardware/events/style`）

## 4. 常用运行方式

### 4.1 全量
```bash
pytest -q
```

### 4.2 仅 unit
```bash
pytest -q -m unit
```

### 4.3 仅 integration
```bash
pytest -q -m integration
```

### 4.4 仅 contract
```bash
pytest -q -m contract
```

### 4.5 组合筛选
```bash
pytest -q -m "tune and unit"
pytest -q -m "api and contract"
pytest -q -m "decision and not integration"
```

## 5. 逐步重组建议（下一步）

1. 新建物理目录：
   - `tests/unit/`
   - `tests/integration/`
   - `tests/contract/`
2. 每次只迁移一小批文件并保持 CI 绿灯。
3. 对慢测试补 `slow` marker（后续可加到 `pytest.ini`）。
4. 通用构造器持续沉淀到 `tests/conftest.py` 或 `tests/helpers/`。
