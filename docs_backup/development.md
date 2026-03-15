# 开发与维护

本文档聚焦“工程维护规则”，避免与快速开始重复。

---

## 1. 目录约定

- `audio_agent/hardware/`：硬件抽象与后端
- `audio_agent/analysis/`：信号分析
- `audio_agent/decision/`：规则/策略/动作执行
- `audio_agent/api/`：API 路由与编排
- `audio_agent/app/`：应用装配与生命周期
- `examples/`：可运行示例
- `tests/`：测试（unit/integration/contract）
- `docs/`：主文档

---

## 2. 本地开发

安装：

```bash
pip install -r requirements.txt
```

运行：

```bash
python examples/run_backend.py
```

测试：

```bash
pytest -q
pytest -q -m unit
pytest -q -m integration
pytest -q -m contract
```

---

## 3. 文档维护规范（新增）

### 3.1 文档分层规则

- `README.md`：仅入口、导航、最短命令
- `getting-started.md`：可运行闭环，不讲深层细节
- 主题文档：讲清“一个主题”的完整细节
- 契约文档：稳定字段与错误码，不混入计划内容
- 计划文档：只讲待办/里程碑，不讲架构细节

### 3.2 去重规则

- 同一概念只保留一个“权威来源”
- 其它文档只做“链接 + 一句话结论”
- 禁止跨文档复制大段相同内容

### 3.3 变更顺序

1. 先改“权威文档”
2. 再改引用链接
3. 最后补计划/完成记录

---

## 4. 示例维护规范（新增）

### 4.1 示例分层

- 主入口示例：`examples/run_backend.py`（必须可用）
- 常用示例：设备/流/分析/决策（少量）
- 专项示例：平台特定、实验性、排障脚本

### 4.2 收敛原则

- 新增示例前先判断能否并入已有示例
- 专项/实验脚本优先放 `examples/legacy/` 或 `examples/experimental/`
- README 只暴露“主入口 + 少量常用示例”

### 4.3 质量底线

- 每个示例必须有用途说明（文件头注释）
- 不可依赖隐式环境变量才能启动（除非明确写明）
- 至少保证主入口示例在 CI/本地可运行

---

## 5. 文档构建

### MkDocs

```bash
mkdocs serve
mkdocs build -d site
```

### Sphinx

```bash
sphinx-apidoc -o docs_sphinx/source audio_agent/analysis -f
sphinx-build -b html docs_sphinx/source docs_sphinx/_build
```

---

## 6. 新增模块建议步骤

1. 先补抽象接口与最小实现
2. 再补最小示例（可运行）
3. 再补测试（至少 unit）
4. 最后更新文档与导航链接
