"""Windows helper to set default audio device using PowerShell/.NET interop.

This implementation invokes PowerShell (available on Windows by default)
and uses Add-Type to compile a small C# COM interop wrapper that calls
the undocumented IPolicyConfig::SetDefaultEndpoint method to change the
system default audio endpoint. No external Python packages required.

`device` may be either an MMDevice ID (string) or a friendly device name;
when a friendly name is provided the script will attempt to match it.
"""

import sys
import subprocess
from typing import Optional


def set_default_device(device: str, mode: str = "output") -> bool:
    """Set default audio device. mode is 'input' or 'output'.

    Returns True on success.
    """
    if sys.platform != "win32":
        return False
    if mode not in ("input", "output"):
        raise ValueError("mode must be 'input' or 'output'")

    # PowerShell script: find device ID by friendly name if necessary,
    # then call SetDefaultEndpoint via COM interop implemented in C#.
    ps = r"""
param($deviceName, $mode)
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;

[ComImport, Guid("870af99c-171d-4f9e-af0d-e63a4faab3a1")] 
class PolicyConfigClient { }

[ComImport, InterfaceType(ComInterfaceType.InterfaceIsIUnknown), Guid("f8679f50-850a-41cf-9c72-430f290290c8")]
interface IPolicyConfig {
    int SetDefaultEndpoint([MarshalAs(UnmanagedType.LPWStr)] string wszDeviceId, int role);
}
'@

function Get-DeviceIdByName($name, $isInput) {
    $MMDeviceEnumerator = New-Object -ComObject MMDeviceEnumerator
    if ($isInput) {
        $col = $MMDeviceEnumerator.EnumerateAudioEndPoints(0,0) # eCapture
    } else {
        $col = $MMDeviceEnumerator.EnumerateAudioEndPoints(1,0) # eRender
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
# If deviceName looks like an ID (contains '{' or '\\') assume it's an ID
if ($deviceName -match '^[0-9a-fA-F-]{36}$' -or $deviceName -like '*{*') {
    $devId = $deviceName
} else {
    $devId = Get-DeviceIdByName $deviceName $isInput
}
if (-not $devId) { exit 2 }

$role = 0 # eConsole
$policy = New-Object PolicyConfigClient
$p = [System.Runtime.InteropServices.Marshal]::GetTypedObjectForIUnknown([System.Runtime.InteropServices.Marshal]::GetIUnknownForObject($policy), [type]::GetType("IPolicyConfig"))
try {
    $hr = $p.SetDefaultEndpoint($devId, $role)
    if ($hr -ne 0) { exit 3 }
} catch { exit 4 }
exit 0
"""

    try:
        # Use -NoProfile to avoid user profile scripts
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
