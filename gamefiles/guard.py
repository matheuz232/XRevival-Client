"""Control Flow Guard, a protection of Windows that some computers have on for Python, closes the program as soon as Unicorn runs anything
(exit code 0xC0000409). leave() starts the same command again with that protection off, only for that process: nothing changes in Windows."""

import ctypes as C
import os
import subprocess
import sys
from ctypes import wintypes as W

import paths

AGAIN = "FR_WITHOUT_GUARD"
POLICY = 7  # ProcessControlFlowGuardPolicy
MITIGATIONS = 0x20007  # PROC_THREAD_ATTRIBUTE_MITIGATION_POLICY
GUARD_OFF = 2 << 40  # PROCESS_CREATION_MITIGATION_POLICY_CONTROL_FLOW_GUARD_ALWAYS_OFF
EXTENDED, HIDDEN, USE_HANDLES = 0x80000, 0x08000000, 0x100


class _Startup(C.Structure):
    _fields_ = [
        ("size", W.DWORD),
        ("names", C.c_void_p * 3),
        ("window", W.DWORD * 7),
        ("flags", W.DWORD),
        ("show", W.WORD * 2),
        ("reserved", C.c_void_p),
        ("handles", W.HANDLE * 3),
        ("attributes", C.c_void_p),
    ]


class _Process(C.Structure):
    _fields_ = [("process", W.HANDLE), ("thread", W.HANDLE), ("ids", W.DWORD * 2)]


def _kernel():
    k = C.WinDLL("kernel32", use_last_error=True)
    k.GetProcessMitigationPolicy.argtypes = [W.HANDLE, C.c_int, C.c_void_p, C.c_size_t]
    k.GetStdHandle.argtypes, k.GetStdHandle.restype = [W.DWORD], W.HANDLE
    k.SetHandleInformation.argtypes = [W.HANDLE, W.DWORD, W.DWORD]
    k.InitializeProcThreadAttributeList.argtypes = [C.c_void_p, W.DWORD, W.DWORD, C.POINTER(C.c_size_t)]
    k.UpdateProcThreadAttribute.argtypes = [C.c_void_p, W.DWORD, C.c_size_t, C.c_void_p, C.c_size_t, C.c_void_p, C.c_void_p]
    k.CreateProcessW.argtypes = [W.LPCWSTR, W.LPWSTR, C.c_void_p, C.c_void_p, W.BOOL, W.DWORD, C.c_void_p, W.LPCWSTR, C.c_void_p, C.c_void_p]
    k.WaitForSingleObject.argtypes = [W.HANDLE, W.DWORD]
    k.GetExitCodeProcess.argtypes = [W.HANDLE, C.POINTER(W.DWORD)]
    return k


def on():
    flags = W.DWORD()
    return bool(_kernel().GetProcessMitigationPolicy(W.HANDLE(-1), POLICY, C.byref(flags), 4) and flags.value & 1)


def run(command):
    """runs it without the protection, with the same input and output as this program; -> exit code"""
    k, size, policy = _kernel(), C.c_size_t(), C.c_uint64(GUARD_OFF)
    k.InitializeProcThreadAttributeList(None, 1, 0, C.byref(size))
    attributes = C.create_string_buffer(size.value)
    start, made, code = _Startup(size=C.sizeof(_Startup), flags=USE_HANDLES, attributes=C.addressof(attributes)), _Process(), W.DWORD()
    for i in range(3):
        start.handles[i] = k.GetStdHandle(W.DWORD(-10 - i).value)
        k.SetHandleInformation(start.handles[i], 1, 1)  # so that it passes to the new process
    if not (
        k.InitializeProcThreadAttributeList(attributes, 1, 0, C.byref(size))
        and k.UpdateProcThreadAttribute(attributes, 0, MITIGATIONS, C.byref(policy), 8, None, None)
        and k.CreateProcessW(
            None, C.create_unicode_buffer(subprocess.list2cmdline(command)), None, None, True, EXTENDED | HIDDEN, None, None, C.byref(start), C.byref(made)
        )
    ):
        raise C.WinError(C.get_last_error())
    k.WaitForSingleObject(made.process, 0xFFFFFFFF)
    k.GetExitCodeProcess(made.process, C.byref(code))
    return code.value


def leave():
    """to be called at the start of a command that uses the emulator"""
    if on() and AGAIN not in os.environ:
        os.environ[AGAIN] = "1"
        sys.stdout.flush()
        sys.exit(run([paths.python_executable(console=True), *sys.orig_argv[1:]]))
