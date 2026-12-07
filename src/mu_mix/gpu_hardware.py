"""PC に載っている GPU の名前（torch が使えるかとは別）。今は Windows だけ。"""

from __future__ import annotations

import sys


def adapter_names() -> list[str]:
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    class DisplayDevice(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("DeviceName", wintypes.WCHAR * 32),
            ("DeviceString", wintypes.WCHAR * 128),
            ("StateFlags", wintypes.DWORD),
            ("DeviceID", wintypes.WCHAR * 128),
            ("DeviceKey", wintypes.WCHAR * 128),
        ]

    names: list[str] = []
    device = DisplayDevice()
    device.cb = ctypes.sizeof(device)
    index = 0
    while ctypes.windll.user32.EnumDisplayDevicesW(None, index, ctypes.byref(device), 0):
        if device.DeviceString not in names:
            names.append(device.DeviceString)
        index += 1
    return names


def accelerator_name(names: list[str] | None = None) -> str | None:
    """分離に使える可能性がある GPU（NVIDIA / Intel Arc）の名前。"""
    for name in adapter_names() if names is None else names:
        if "NVIDIA" in name or ("Intel" in name and "Arc" in name):
            return name
    return None
