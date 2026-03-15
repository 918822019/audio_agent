# 开发与项目结构（Merged）

本文档合并了原来的 `development.md` 与 `project_structure.md`，用于快速说明项目目录、开发流程与文档维护规范，便于新同学快速上手。

---

## 项目结构（精简索引）

核心目录：

- `audio_agent/`：后端主代码
  - `analysis/`：频谱、动态、延迟
  - `decision/`：规则、策略、执行器
  - `hardware/`：硬件抽象与后端
  - `api/`：FastAPI 路由与调优接口
  - `app/`：应用装配与生命周期

- `frontend/`：页面、脚本、样式
- `examples/`：可运行示例（主入口：`run_backend.py`）
- `tests/`：unit / integration / contract
- `docs/`：主文档

---

## 本地开发与运行

安装依赖：

```bash
pip install -r requirements.txt
```

运行主服务：

```bash
python examples/run_backend.py
```

测试：

```bash
pytest -q
pytest -q -m unit
```

---

## 文档维护规范（精要）

- 分层说明：
  - `README.md`：入口与最短路径
  - `getting-started.md`：可运行闭环
  - 主题文档：讲清“一个主题”的完整细节
  - 契约文档：稳定字段与错误码
  - 计划文档：里程碑与待办

- 去重规则：同一概念只保留一个权威来源，其他位置用链接。
- 变更顺序：先改权威文档 → 再改引用 → 最后补计划/记录。

---

## 示例与维护建议

- 示例分层：主入口示例保持可用，低频/实验示例归档到 `examples/legacy/`。
- 每个示例需文件头说明用途与输入输出。
