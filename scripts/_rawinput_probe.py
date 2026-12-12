"""Probe: order of WH_MOUSE_LL vs WM_INPUT for wheel events, and whether a hook-blocked event still yields raw input.

Injects up, down, up, down (net zero scroll); the hook blocks events 2 and 3.
"""
import ctypes
import ctypes.wintypes as wt
import struct
import threading
import time

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t

WH_MOUSE_LL, WM_MOUSEWHEEL, WM_INPUT = 14, 0x020A, 0x00FF
RIDEV_INPUTSINK, RID_INPUT, RI_MOUSE_WHEEL = 0x100, 0x10000003, 0x0400
HWND_MESSAGE = wt.HWND(-3)
PM_REMOVE = 1


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [("usUsagePage", wt.USHORT), ("usUsage", wt.USHORT), ("dwFlags", wt.DWORD), ("hwndTarget", wt.HWND)]


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ctypes.c_size_t)]


class INPUT(ctypes.Structure):
    _fields_ = [("type", wt.DWORD), ("mi", MOUSEINPUT)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT]
kernel32.GetModuleHandleW.restype = wt.HMODULE

HEADER = 8 + 2 * ctypes.sizeof(ctypes.c_void_p)  # dwType, dwSize, hDevice, wParam
trace = []
hook_count = [0]


@HOOKPROC
def hook(n, wp, lp):
    if n == 0 and wp == WM_MOUSEWHEEL:
        hook_count[0] += 1
        i = hook_count[0]
        info = ctypes.cast(lp, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
        delta = ctypes.c_short(info.mouseData >> 16).value
        blocked = i in (2, 3)
        trace.append(f"{time.perf_counter():.4f} HOOK #{i} delta={delta:+d} {'BLOCK' if blocked else 'pass'}")
        if blocked:
            return 1
    return user32.CallNextHookEx(None, n, wp, lp)


@WNDPROC
def wndproc(hwnd, msg, wp, lp):
    if msg == WM_INPUT:
        size = wt.UINT(0)
        user32.GetRawInputData(lp, RID_INPUT, None, ctypes.byref(size), HEADER)
        buf = ctypes.create_string_buffer(size.value)
        user32.GetRawInputData(lp, RID_INPUT, buf, ctypes.byref(size), HEADER)
        dev = struct.unpack_from("P", buf.raw, 8)[0]
        flags, data = struct.unpack_from("HH", buf.raw, HEADER + 4)
        if flags & RI_MOUSE_WHEEL:
            trace.append(f"{time.perf_counter():.4f} RAW  dev=0x{dev:x} delta={ctypes.c_short(data).value:+d}")
    return user32.DefWindowProcW(hwnd, msg, wp, lp)


def inject():
    time.sleep(0.3)
    for d in (120, -120, 120, -120):
        inp = INPUT(type=0, mi=MOUSEINPUT(0, 0, ctypes.c_uint32(d).value, 0x0800, 0, 0))
        user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))
        time.sleep(0.2)


def main():
    hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW(lpfnWndProc=wndproc, hInstance=hinst, lpszClassName="WheelProbe")
    user32.RegisterClassW(ctypes.byref(wc))
    hwnd = user32.CreateWindowExW(0, "WheelProbe", None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, hinst, None)
    rid = RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK, hwnd)
    ok = user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid))
    hh = user32.SetWindowsHookExW(WH_MOUSE_LL, hook, hinst, 0)
    print(f"hwnd={hwnd} rawinput={ok} hook={bool(hh)} INPUT size={ctypes.sizeof(INPUT)}")
    threading.Thread(target=inject, daemon=True).start()
    end = time.monotonic() + 1.8
    msg = wt.MSG()
    while time.monotonic() < end:
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        time.sleep(0.001)
    user32.UnhookWindowsHookEx(hh)
    print("\n".join(trace))


main()
