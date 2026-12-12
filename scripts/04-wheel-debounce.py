"""Software debounce for a worn wheel encoder: swallow wheel notches that reverse direction too soon.

Usage: 04-wheel-debounce.py [window_ms=120]
A worn encoder emits a spurious opposite notch mid-scroll (scroll down -> one step up).
A notch whose direction differs from the last ACCEPTED notch, arriving within window_ms of it,
is dropped. A deliberate reversal after a pause longer than window_ms passes untouched.
It cannot recover notches the encoder never sends (wheel that "stops"): that needs cleaning or a new encoder.
Ctrl+C prints the number of blocked notches.
"""
import ctypes
import ctypes.wintypes as wt
import sys
import time

WINDOW_MS = int(sys.argv[1]) if len(sys.argv) > 1 else 120

WH_MOUSE_LL = 14
WM_MOUSEWHEEL = 0x020A
LLMHF_INJECTED = 0x01
PM_REMOVE = 0x0001


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
kernel32.GetModuleHandleW.restype = wt.HMODULE

state = {"dir": 0, "t": 0}
stats = {"passed": 0, "blocked": 0}


@HOOKPROC
def hook(n_code, w_param, l_param):
    if n_code == 0 and w_param == WM_MOUSEWHEEL:
        info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
        if not info.flags & LLMHF_INJECTED:
            delta = ctypes.c_short(info.mouseData >> 16).value
            direction = 1 if delta > 0 else -1
            # Compared with the last ACCEPTED notch, so a burst of bounces cannot flip the reference.
            # Tick counts wrap every 49.7 days.
            if state["dir"] and direction != state["dir"] and (info.time - state["t"]) & 0xFFFFFFFF < WINDOW_MS:
                stats["blocked"] += 1
                return 1
            state["dir"], state["t"] = direction, info.time
            stats["passed"] += 1
    return user32.CallNextHookEx(None, n_code, w_param, l_param)


def main() -> int:
    # Same mutex as 05: two stacked filters would each judge only the other's survivors.
    kernel32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
    kernel32.CreateMutexW.restype = wt.HANDLE
    mutex = kernel32.CreateMutexW(None, False, "Local\\RazerWheelDebounce")  # kept alive until exit
    if not mutex:
        print(f"CreateMutexW failed: {ctypes.get_last_error()}")
        return 1
    if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
        print("another debounce filter is already running (05, scheduled task 'Razer wheel debounce'?)")
        return 1
    hhook = user32.SetWindowsHookExW(WH_MOUSE_LL, hook, kernel32.GetModuleHandleW(None), 0)
    if not hhook:
        print(f"SetWindowsHookEx failed: {ctypes.get_last_error()}")
        return 1
    print(f"Wheel debounce active (window {WINDOW_MS} ms). Ctrl+C to stop.", flush=True)
    msg = wt.MSG()
    try:
        while True:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.002)
    except KeyboardInterrupt:
        pass
    finally:
        user32.UnhookWindowsHookEx(hhook)
    print(f"passed={stats['passed']} blocked={stats['blocked']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
