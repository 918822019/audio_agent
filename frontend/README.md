# frontend 目录说明

本目录是前端页面与静态资源入口。

## 目录定位

- 根目录 `frontend/*.html`：当前页面入口。
- `frontend/panels/`、`frontend/components/`、`frontend/services/`：
  页面片段与模块化子目录。
- `frontend/controls/`、`frontend/styles/`：
  当前脚本与样式 canonical 路径。
- 根目录 `frontend/*.js`、`frontend/*.css` 同名文件：
  兼容入口，仅用于保留旧引用。

## 维护规则

1. 新增功能优先放模块化目录（`controls/`、`styles/`、`components/`）。
2. HTML 页面优先引用 canonical 路径。
3. 根目录同名资源只保留兼容职责，不继续膨胀。
