# Windows 部署指南

本文用于在 Windows 10/11 上部署 `audio_agent`（开发/本地运行场景）。

## 1. 前置要求

- Windows 10/11（建议 64 位）
- Python 3.10+（建议 3.10~3.12）
- 可用麦克风设备（真实采样/自动调音需要）

建议先确认：

```powershell
python --version
pip --version
```

## 2. 获取代码并创建虚拟环境

在 PowerShell 中执行（项目根目录）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

如果你在企业环境里限制了脚本执行，可临时放开当前会话：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

## 3. 启动 API + 前端控制台

项目已经在 FastAPI 中挂载了 `frontend/`，启动后直接访问根路径即可：

```powershell
uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
```

浏览器打开：

- http://127.0.0.1:9000/

你可以在控制台里直接使用：

- 虚拟声卡测试
- 真实麦克风测试
- 开播前一键预检
- 风格自动调声（含 Prompt 驱动）
- 真实麦克风多参数自动调音（含 Prompt 驱动）

## 4. 命令行快速验证

> Windows 下不要使用 `PYTHONPATH=$PWD`（这是 Unix 写法）。

PowerShell 写法如下：

```powershell
$env:PYTHONPATH = (Get-Location).Path
python examples\list_devices.py
python examples\stream_demo.py
python examples\analyze_demo.py
python examples\decision_demo.py
```

运行测试：

```powershell
$env:PYTHONPATH = (Get-Location).Path
pytest -q
```

## 5. 常见问题与排障

### 5.1 打不开麦克风 / 找不到输入设备

- 打开 **设置 → 隐私和安全性 → 麦克风**，允许桌面应用访问麦克风。
- 关闭可能占用设备的应用（会议软件、直播软件、DAW）。
- 在“声音设置”中确认默认输入设备存在且工作正常。

### 5.2 `ModuleNotFoundError: audio_agent`

- 你可能不在项目根目录运行。
- 或未设置 `PYTHONPATH`。请先执行：

```powershell
$env:PYTHONPATH = (Get-Location).Path
```

### 5.3 `uvicorn` 启动后端口冲突

如果 9000 被占用：

```powershell
netstat -ano | findstr :9000
taskkill /PID <PID> /F
```

或者换端口：

```powershell
uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9010
```

### 5.4 `sounddevice` 相关异常

- 升级 pip 后重新安装依赖。
- 确认 Python 与系统架构一致（都为 x64）。
- 先运行 `examples\list_devices.py` 看设备枚举是否正常。

## 6. 生产化建议（Windows）

如果你要长期运行：

- 使用固定 Python 版本和独立虚拟环境。
- 将 `uvicorn` 注册为 Windows 服务（如 NSSM 或任务计划程序）。
- 把日志和配置目录固定到可备份路径。
- 升级前先执行 `pytest -q` 和核心接口 smoke test。
