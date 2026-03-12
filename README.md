# audio_agent — 声卡诊断与调优工具箱

![build](https://img.shields.io/badge/build-passing-brightgreen) ![python](https://img.shields.io/badge/python-3.8%2B-blue)

`audio_agent` 提供跨平台的音频硬件抽象、实时与离线信号分析，以及基于规则的决策引擎。

快速开始（在项目根目录运行）：

```bash
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
PYTHONPATH=$PWD python examples/analyze_usage.py
```

Windows 快速部署（PowerShell）：

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
uvicorn audio_agent.api.server:app --host 127.0.0.1 --port 9000
```

浏览器访问：`http://127.0.0.1:9000/`

完整 Windows 步骤见：`docs/windows-deployment.md`

启动文档本地预览（推荐先安装 mkdocs-material）：

```bash
python -m pip install mkdocs-material
python -m mkdocs serve
```

主要目录：

- `audio_agent/hardware/`：后端实现与抽象接口
- `audio_agent/analysis/`：FFT、动态范围与延迟测量
- `audio_agent/decision/`：规则与动作执行器
- `examples/`：示例脚本
- `tests/`：自动化测试

更多资料请查看文档站点：`docs/`（MkDocs）与 `docs_sphinx/`（Sphinx API）。
