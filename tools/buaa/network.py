"""Check current WLAN association on the selected physical NIC before every POST."""

import ctypes as ct
import re


def connected(index):
    ip, wlan = ct.windll.iphlpapi, ct.windll.wlanapi
    luid = ct.c_ulonglong()
    guid = ct.create_string_buffer(16)
    if ip.ConvertInterfaceIndexToLuid(index, ct.byref(luid)) or ip.ConvertInterfaceLuidToGuid(
        ct.byref(luid), guid
    ):
        return False
    handle, version = ct.c_void_p(), ct.c_uint()
    if wlan.WlanOpenHandle(2, None, ct.byref(version), ct.byref(handle)):
        return False
    size, ptr = ct.c_uint(), ct.c_void_p()
    try:
        # wlan_intf_opcode_current_connection; two DWORDs, WCHAR[256], DOT11_SSID
        if wlan.WlanQueryInterface(handle, guid, 7, None, ct.byref(size), ct.byref(ptr), None):
            return False
        if size.value < 556:
            return False
        length = ct.c_uint.from_address(ptr.value + 520).value
        if not 0 < length <= 32:
            return False
        ssid = ct.string_at(ptr.value + 524, length)
        return bool(re.fullmatch(rb"BUAA(?:[-_ ].*)?", ssid, re.I))
    finally:
        if ptr:
            wlan.WlanFreeMemory(ptr)
        wlan.WlanCloseHandle(handle, None)
