# 快速开始

> 如果你在 Windows 上部署，请优先参考 [Windows 部署指南](windows-deployment.md)。

## 1. 环境准备

- 建议 Python 3.10+
- 建议使用虚拟环境（项目中已有 `.venv`）

安装依赖：

```bash
pip install -r requirements.txt
```

Windows PowerShell 对应命令：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 2. 常用运行命令

在项目根目录执行：

```bash
PYTHONPATH=$PWD python examples/list_devices.py
PYTHONPATH=$PWD python examples/stream_demo.py
PYTHONPATH=$PWD python examples/analyze_demo.py
PYTHONPATH=$PWD python examples/decision_demo.py
```

Windows PowerShell 对应写法：

```powershell
$env:PYTHONPATH = (Get-Location).Path
python examples\list_devices.py
python examples\stream_demo.py
python examples\analyze_demo.py
python examples\decision_demo.py
```

macOS 集成测试（需麦克风权限）：

```bash
PYTHONPATH=$PWD python examples/macos_integration_test.py
```

## 3. 快速验证（推荐顺序）

1. 先跑 `list_devices.py`，确认设备枚举正常。
2. 再跑 `stream_demo.py`，确认输入流可开启。
3. 跑 `analyze_demo.py`，确认分析指标可输出。
4. 跑 `decision_demo.py`，确认规则与策略链路可执行。

## 4. 常见问题

### 无法打开输入设备

- 检查系统麦克风权限（尤其 macOS）
- 确认设备未被其他应用独占
- 降低采样率或通道数重试

### Windows 下命令执行策略报错（`Activate.ps1`）

- 可先执行：

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

### 分析结果异常（例如全是 `-inf`）

- 检查输入数据是否为静音
- 检查 PCM 范围是否在 `[-1.0, 1.0]`
- 检查 `samplerate` 与真实流参数是否一致

### 延迟估计不稳定

- 使用包含瞬态的参考信号（脉冲、扫频）
- 提高信号信噪比后再估计
- 适当缩小 `max_lag_seconds`
