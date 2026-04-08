# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/backends/_windows_util.py
"""用于 Windows 的默认音频设备设置辅助工具（基于 PowerShell/.NET 互操作）。

该实现会调用 Windows 默认可用的 PowerShell，并通过 Add-Type
动态编译一段 C# COM 互操作封装，调用未公开的
IPolicyConfig::SetDefaultEndpoint 来修改系统默认音频端点。
无需额外安装第三方 Python 包。

`device` 可以是 MMDevice ID（字符串）或设备友好名称；
传入名称时脚本会尝试匹配对应设备。
"""

import sys
import subprocess
from typing import Optional


# 函数 `set_default_device`：自动注释模板，需补充详细说明（Google 风格）。
def set_default_device(device: str, mode: str = "output") -> bool:
    """设置默认音频设备，``mode`` 取值为 'input' 或 'output'。

    成功返回 True。
    """
    if sys.platform != "win32":
        return False
    if mode not in ("input", "output"):
        raise ValueError("mode must be 'input' or 'output'")

    # PowerShell 脚本：必要时先用设备名解析设备 ID，
    # 然后通过 C# COM 互操作调用 SetDefaultEndpoint。
    ps = r"""
param($deviceName, $mode)
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

[ComImport, Guid("870af99c-171d-4f9e-af0d-e63a4faab3a1")] 
# 类 `PolicyConfigClient`：自动注释模板，需补充详细说明（Google 风格）。
class PolicyConfigClient { }

[ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("f8679f50-850a-41cf-9c72-430f290290c8")]
interface IPolicyConfig {
    int SetDefaultEndpoint([MarshalAs(UnmanagedType.LPWStr)] string wszDeviceId, int role);
}
'@

function Get-DeviceIdByName($name, $isInput) {
    $MMDeviceEnumerator = New-Object -ComObject MMDeviceEnumerator
    if ($isInput) {
        $col = $MMDeviceEnumerator.EnumerateAudioEndPoints(0,0) # 输入端点
    } else {
        $col = $MMDeviceEnumerator.EnumerateAudioEndPoints(1,0) # 输出端点
    }
    foreach ($d in $col) {
        if ($d.FriendlyName -eq $name -or $d.FriendlyName -like "*$name*") {
            return $d.Id
        }
    }
    return $null
}

$isInput = $mode -eq 'input'
$devId = $null
# 若 deviceName 看起来像 ID（包含 '{' 或 '\\'），则直接按 ID 处理
if ($deviceName -match '^[0-9a-fA-F-]{36}$' -or $deviceName -like '*{*') {
    $devId = $deviceName
} else {
    $devId = Get-DeviceIdByName $deviceName $isInput
}
if (-not $devId) { exit 2 }

$role = 0 # 控制台角色
$policy = New-Object PolicyConfigClient
$p = [System.Runtime.InteropServices.Marshal]::GetTypedObjectForIUnknown([System.Runtime.InteropServices.Marshal]::GetIUnknownForObject($policy), [type]::GetType("IPolicyConfig"))
try {
    $hr = $p.SetDefaultEndpoint($devId, $role)
    if ($hr -ne 0) { exit 3 }
} catch { exit 4 }
exit 0
"""

    try:
        # 使用 -NoProfile，避免受用户 PowerShell 配置脚本影响
        completed = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                ps,
                "-deviceName",
                device,
                "-mode",
                mode,
            ],
            check=False,
        )
        return completed.returncode == 0
    except Exception:
        return False
