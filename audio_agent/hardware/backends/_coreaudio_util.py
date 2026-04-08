# 注：已由自动工具添加中文行内注释（遵循 Google 风格）。文件：audio_agent/hardware/backends/_coreaudio_util.py
"""基于 ctypes 的纯 Python CoreAudio 辅助工具。

提供 `set_default_device(uid, mode)`，可通过 CoreAudio 设备 UID
设置系统默认输入/输出设备。本实现直接通过 `ctypes` 调用
CoreAudio/CoreFoundation API，无需编译外部代码或安装额外系统工具。

限制：
- 仅适用于 macOS，且依赖 CoreAudio/CoreFoundation 框架（macOS 自带）。
- 依赖框架中可导出的 CoreAudio 常量。
"""

from ctypes import (
    CDLL,
    Structure,
    POINTER,
    c_uint32,
    c_uint64,
    c_void_p,
    c_char_p,
    c_size_t,
    byref,
)
from ctypes.util import find_library
from typing import Optional


    _fields_ = [("mSelector", c_uint32), ("mScope", c_uint32), ("mElement", c_uint32)]
    """执行 `AudioObjectPropertyAddress` 相关逻辑。自动生成注释，请校验并补充。
    """


def _load_frameworks():
    """执行 `_load_frameworks` 相关逻辑。自动生成注释，请校验并补充。
    
    Returns:
        Any: 返回值说明。
    """
    coreaudio_path = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
    corefoundation_path = (
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
    )
    try:
        coreaudio = CDLL(coreaudio_path)
        cf = CDLL(corefoundation_path)
        return coreaudio, cf
    except Exception:
        # 回退到 find_library 路径
        ca = find_library("CoreAudio")
        cfpath = find_library("CoreFoundation")
        if ca and cfpath:
            return CDLL(ca), CDLL(cfpath)
    return None, None


# 函数 `set_default_device`：自动注释模板，需补充详细说明（Google 风格）。
def set_default_device(
    uid: str, mode: str = "input", timeout: Optional[float] = 5.0
) -> bool:
    """通过 CoreAudio UID 设置系统默认设备。

    mode 必须是 'input' 或 'output'。成功返回 True。
    """
    if mode not in ("input", "output"):
        raise ValueError("mode must be 'input' or 'output'")

    coreaudio, cf = _load_frameworks()
    if coreaudio is None or cf is None:
        return False

    try:
        # 读取框架导出的常量
        kDeviceForUID = c_uint32.in_dll(
            coreaudio, "kAudioHardwarePropertyDeviceForUID"
        ).value
        kDefaultInput = c_uint32.in_dll(
            coreaudio, "kAudioHardwarePropertyDefaultInputDevice"
        ).value
        kDefaultOutput = c_uint32.in_dll(
            coreaudio, "kAudioHardwarePropertyDefaultOutputDevice"
        ).value
        kScopeGlobal = c_uint32.in_dll(
            coreaudio, "kAudioObjectPropertyScopeGlobal"
        ).value
        kElementMaster = c_uint32.in_dll(
            coreaudio, "kAudioObjectPropertyElementMaster"
        ).value
    except Exception:
        return False

    # CFStringCreateWithCString
    try:
        CFStringCreateWithCString = cf.CFStringCreateWithCString
        CFStringCreateWithCString.argtypes = [c_void_p, c_char_p, c_uint32]
        CFStringCreateWithCString.restype = c_void_p
        # kCFStringEncodingUTF8 = 0x08000100
        kCFStringEncodingUTF8 = 0x08000100
        uid_cf = CFStringCreateWithCString(
            None, uid.encode("utf-8"), kCFStringEncodingUTF8
        )
    except Exception:
        return False

    # 准备属性地址：将 UID 映射到 AudioDeviceID
    addr = AudioObjectPropertyAddress(kDeviceForUID, kScopeGlobal, kElementMaster)

    # 准备 inData：指向 CFStringRef 变量的指针
    uid_ref = c_void_p(uid_cf)
    inQualifierDataSize = c_uint32(
        c_size_t(c_void_p).value if False else c_size_t().value
    )
    # 实际上传入的是 CFStringRef 指针：大小为 sizeof(void*)
    import ctypes

    inQualifierDataSize = c_uint32(ctypes.sizeof(c_void_p))
    inQualifierData = byref(uid_ref)

    # 调用 AudioObjectGetPropertyData 获取 AudioDeviceID
    AudioObjectGetPropertyData = coreaudio.AudioObjectGetPropertyData
    AudioObjectGetPropertyData.argtypes = [
        c_uint32,
        POINTER(AudioObjectPropertyAddress),
        c_uint32,
        c_void_p,
        POINTER(c_uint32),
        c_void_p,
    ]
    AudioObjectGetPropertyData.restype = c_uint32

    device = c_uint32(0)
    dataSize = c_uint32(ctypes.sizeof(device))
    err = AudioObjectGetPropertyData(
        c_uint32(0),
        byref(addr),
        inQualifierDataSize,
        inQualifierData,
        byref(dataSize),
        byref(device),
    )
    if err != 0:
        try:
            # 释放 CFString
            cf.CFRelease(uid_cf)
        except Exception:
            pass
        return False

    # 继续设置默认输入/输出设备属性
    selector = kDefaultInput if mode == "input" else kDefaultOutput
    addr2 = AudioObjectPropertyAddress(selector, kScopeGlobal, kElementMaster)

    AudioObjectSetPropertyData = coreaudio.AudioObjectSetPropertyData
    AudioObjectSetPropertyData.argtypes = [
        c_uint32,
        POINTER(AudioObjectPropertyAddress),
        c_uint32,
        c_void_p,
        c_uint32,
        c_void_p,
    ]
    AudioObjectSetPropertyData.restype = c_uint32

    err2 = AudioObjectSetPropertyData(
        c_uint32(0),
        byref(addr2),
        c_uint32(0),
        None,
        c_uint32(ctypes.sizeof(device)),
        byref(device),
    )

    try:
        cf.CFRelease(uid_cf)
    except Exception:
        pass

    return err2 == 0
