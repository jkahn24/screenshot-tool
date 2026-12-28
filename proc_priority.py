"""Run at normal priority, whatever started the tool.

Windows Task Scheduler starts programs at low CPU, disk and memory priority.
Low-memory-priority pages are evicted first, so after some idle time the hotkey
had to read the whole tool back from disk before the overlay could open.
"""

import ctypes
from ctypes import wintypes


def use_normal_priority():
    """Set CPU, memory and disk priority of this process to normal."""
    k32   = ctypes.WinDLL("kernel32")
    ntdll = ctypes.WinDLL("ntdll")
    k32.GetCurrentProcess.restype = wintypes.HANDLE
    k32.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    k32.SetProcessInformation.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    ntdll.NtSetInformationProcess.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.ULONG]

    me = k32.GetCurrentProcess()
    memory, disk = wintypes.ULONG(5), wintypes.ULONG(2)   # both "normal"
    k32.SetPriorityClass(me, 0x20)                                 # NORMAL_PRIORITY_CLASS
    k32.SetProcessInformation(me, 0, ctypes.byref(memory), 4)      # ProcessMemoryPriority
    ntdll.NtSetInformationProcess(me, 33, ctypes.byref(disk), 4)   # ProcessIoPriority
