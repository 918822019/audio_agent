# 开发与维护

## 目录约定

- `audio_agent/hardware/`：硬件抽象与后端
- `audio_agent/analysis/`：信号分析
- `audio_agent/decision/`：规则/策略/动作执行
- `examples/`：可运行示例
- `tests/`：单元测试
- `docs/`：MkDocs 页面

## 本地开发

安装依赖：

```bash
pip install -r requirements.txt
```

运行测试：

```bash
PYTHONPATH=$PWD pytest -q
```

## 文档构建

### MkDocs（站点文档）

```bash
mkdocs serve
mkdocs build -d site
```

### Sphinx（API 文档）

```bash
sphinx-apidoc -o docs_sphinx/source audio_agent/analysis -f
sphinx-build -b html docs_sphinx/source docs_sphinx/_build
```

## 新增模块的建议步骤

1. 先补抽象接口与最小实现
2. 补一个 `examples/` 级别的可运行示例
3. 补对应 `tests/` 覆盖核心行为
4. 更新 `docs/` 中的模块说明页面

## 文档维护规则（建议）

- 每个模块只维护一份“主说明页”（位于 `docs/`）
- 代码目录中的 `README` 只保留“模块概览 + 跳转链接”
- 变更接口时，优先同步更新 `docs/` 再提交
