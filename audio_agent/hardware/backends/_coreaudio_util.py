"""Pure-Python CoreAudio helper using ctypes.

Provides `set_default_device(uid, mode)` which sets the system default
input/output device by CoreAudio device UID. This implementation uses
`ctypes` to call CoreAudio and CoreFoundation APIs directly and does not
require compiling external code or installing additional system tools.

Limitations:
- Requires macOS and the CoreAudio/CoreFoundation frameworks (present on macOS).
- Relies on exported CoreAudio constants being available in the frameworks.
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


class AudioObjectPropertyAddress(Structure):
    _fields_ = [("mSelector", c_uint32), ("mScope", c_uint32), ("mElement", c_uint32)]


def _load_frameworks():
    coreaudio_path = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
    corefoundation_path = (
        "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
    )
    try:
        coreaudio = CDLL(coreaudio_path)
        cf = CDLL(corefoundation_path)
        return coreaudio, cf
    except Exception:
        # try find_library fallback
        ca = find_library("CoreAudio")
        cfpath = find_library("CoreFoundation")
        if ca and cfpath:
            return CDLL(ca), CDLL(cfpath)
    return None, None


def set_default_device(
    uid: str, mode: str = "input", timeout: Optional[float] = 5.0
) -> bool:
    """Set the system default device by CoreAudio UID.

    mode must be 'input' or 'output'. Returns True on success.
    """
    if mode not in ("input", "output"):
        raise ValueError("mode must be 'input' or 'output'")

    coreaudio, cf = _load_frameworks()
    if coreaudio is None or cf is None:
        return False

    try:
        # Load constants exported by the framework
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

    # Prepare property address to map UID -> AudioDeviceID
    addr = AudioObjectPropertyAddress(kDeviceForUID, kScopeGlobal, kElementMaster)

    # Prepare inData: pointer to CFStringRef variable
    uid_ref = c_void_p(uid_cf)
    inQualifierDataSize = c_uint32(
        c_size_t(c_void_p).value if False else c_size_t().value
    )
    # In practice we pass pointer to CFStringRef: size is sizeof(void*)
    import ctypes

    inQualifierDataSize = c_uint32(ctypes.sizeof(c_void_p))
    inQualifierData = byref(uid_ref)

    # Call AudioObjectGetPropertyData to get AudioDeviceID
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
            # release CFString
            cf.CFRelease(uid_cf)
        except Exception:
            pass
        return False

    # Now set default input/output device property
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
