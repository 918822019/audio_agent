# 快速开始

> Windows 用户请优先看：`windows-deployment.md`

本文档只保留“最短可运行路径”。  
更完整导航见：`docs_and_examples_guide.md`

---

## 1. 环境准备

- Python 3.10+
- 建议使用虚拟环境

安装依赖：

```bash
pip install -r requirements.txt
```

Windows PowerShell：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

---

## 2. 启动项目（唯一推荐入口）

在项目根目录执行：

```bash
python examples/run_backend.py
```

浏览器打开：

- http://127.0.0.1:9000/

---

## 3. 快速验证（推荐顺序）

1. 打开首页，进入开发者平台
2. 执行一次硬件信息刷新
3. 执行一次虚拟调优（无需真实麦克风）
4. 执行一次 API 测试：

```bash
pytest -q -m unit
```

---

## 4. 常用命令（按需）

```bash
pytest -q
pytest -q -m integration
pytest -q -m contract
```

---

## 5. 常见问题

### 5.1 无法打开输入设备

- 检查系统麦克风权限
- 确认设备未被其它应用独占
- 降低采样率或通道数后重试

### 5.2 Windows 激活脚本报错（`Activate.ps1`）

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### 5.3 分析结果异常（如全是 `-inf`）

- 输入可能是静音
- PCM 范围是否在 `[-1.0, 1.0]`
- `samplerate` 与真实流参数是否一致

---

## Windows 部署

本文节合并自 `windows-deployment.md`，包含在 Windows 上的快速部署与排障要点。

### 前置要求

- Windows 10/11（建议 64 位）
- Python 3.10+（建议 3.10~3.12）
- 可用麦克风设备

建议先确认：

```powershell
python --version
pip --version
```

### 获取代码并创建虚拟环境（PowerShell）

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果企业环境限制脚本执行，可临时放开当前会话：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### 启动 API + 前端控制台

```powershell
uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
```

浏览器打开：http://127.0.0.1:9000/

### 常见问题与排障（摘录）

- 打不开麦克风：检查隐私设置并关闭占用应用
- `ModuleNotFoundError: audio_agent`：设置 `PYTHONPATH`，确保在项目根目录运行
- 9000 端口冲突：查看占用 PID 或换端口
