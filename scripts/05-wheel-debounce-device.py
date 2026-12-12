"""Wheel debounce limited to one device (default: any Razer, VID 1532).

Usage: 05-wheel-debounce-device.py [window_ms=120] [device_substring=VID_1532] [hold_ms=80] [compensate=0|1]

Hold-on-reversal logic (scripts/debouncer.py, replayable with scripts/replay_debouncer.py), applied only
while the last wheel event came from the target device. Held or released notches are re-injected with
SendInput from the window procedure (never from inside the hook); injected events pass the hook untouched. Probe results (scripts/_rawinput_probe.py, 2026-12-12):
- WH_MOUSE_LL runs ~0.1 ms BEFORE WM_INPUT for the same event. The hook first drains the WM_INPUT already
  queued, so it never lags behind the message loop, but the raw input of the event being judged normally
  does not exist yet: the decision still uses the device of the PREVIOUS wheel event, and the first notch
  after switching mouse is judged with the other device's policy.
- An event blocked by the hook still produces raw input: device tracking never goes blind, but raw-input
  consumers (many games) are NOT protected by this filter, nor by 04.
Windows silently removes a low-level hook whose call exceeds LowLevelHooksTimeout (sleep/resume, heavy load):
the hook is reinstalled on resume and whenever raw wheel input arrives while the hook has been silent > 2 s.
"""
import ctypes
import ctypes.wintypes as wt
import struct
import sys
import time

from debouncer import Debouncer

WINDOW_MS = int(sys.argv[1]) if len(sys.argv) > 1 else 120
TARGET = (sys.argv[2] if len(sys.argv) > 2 else "VID_1532").upper()
HOLD_MS = int(sys.argv[3]) if len(sys.argv) > 3 else 80
COMPENSATE = len(sys.argv) > 4 and sys.argv[4] in ("1", "true", "compensate")
WM_TIMER, WM_APP_INJECT, HOLD_TIMER_ID = 0x0113, 0x8001, 1
MOUSEEVENTF_WHEEL, WHEEL_DELTA = 0x0800, 120
HOOK_STALE_S = 2.0

WH_MOUSE_LL, WM_MOUSEWHEEL, WM_INPUT, WM_INPUT_DEVICE_CHANGE, WM_POWERBROADCAST = 14, 0x020A, 0x00FF, 0x00FE, 0x0218
PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC = 0x0007, 0x0012
LLMHF_INJECTED = 0x01
RIDEV_INPUTSINK, RIDEV_DEVNOTIFY = 0x100, 0x2000
RID_INPUT, RIDI_DEVICENAME, RI_MOUSE_WHEEL = 0x10000003, 0x20000007, 0x0400
HWND_MESSAGE = wt.HWND(-3)
PM_REMOVE, PM_QS_INPUT = 0x0001, 0x0407 << 16
QS_ALLINPUT, MWMO_INPUTAVAILABLE = 0x04FF, 0x0004
DEVICE_NOTIFY_WINDOW_HANDLE = 0
ERROR_ALREADY_EXISTS = 183

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
LRESULT = ctypes.c_ssize_t
HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, wt.WPARAM, wt.LPARAM)
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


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


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int), ("cbWndExtra", ctypes.c_int),
                ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON), ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH),
                ("lpszMenuName", wt.LPCWSTR), ("lpszClassName", wt.LPCWSTR)]


user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, wt.WPARAM, wt.LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.GetRawInputData.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT), wt.UINT]
user32.GetRawInputData.restype = ctypes.c_int
# Returns (UINT)-1 on failure: a signed restype makes that a plain -1.
user32.GetRawInputDeviceInfoW.argtypes = [wt.HANDLE, wt.UINT, wt.LPVOID, ctypes.POINTER(wt.UINT)]
user32.GetRawInputDeviceInfoW.restype = ctypes.c_int
user32.MsgWaitForMultipleObjectsEx.argtypes = [wt.DWORD, wt.LPVOID, wt.DWORD, wt.DWORD, wt.DWORD]
user32.MsgWaitForMultipleObjectsEx.restype = wt.DWORD
user32.RegisterSuspendResumeNotification.argtypes = [wt.HANDLE, wt.DWORD]
user32.RegisterSuspendResumeNotification.restype = wt.HANDLE
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, wt.LPVOID]
user32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendInput.argtypes = [wt.UINT, ctypes.c_void_p, ctypes.c_int]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
kernel32.CreateMutexW.restype = wt.HANDLE

HEADER = 8 + 2 * ctypes.sizeof(ctypes.c_void_p)  # RAWINPUTHEADER: dwType, dwSize, hDevice, wParam
WHEEL_OFFSET = HEADER + 4  # RAWMOUSE: usFlags + padding, then usButtonFlags, usButtonData

device_is_target: dict[int, bool] = {}
state = {"last_target": False, "hhook": None, "hook_seen": 0.0, "hinst": None, "hwnd": None}
stats = {"other_device": 0, "rehooks": 0, "injected": 0}
deb = Debouncer(WINDOW_MS, HOLD_MS, COMPENSATE)
inject_queue: list[int] = []


def inject(directions: list[int]) -> None:
    if not directions:
        return
    arr = (INPUT * len(directions))(*[
        INPUT(type=0, mi=MOUSEINPUT(0, 0, (d * WHEEL_DELTA) & 0xFFFFFFFF, MOUSEEVENTF_WHEEL, 0, 0)) for d in directions])
    stats["injected"] += user32.SendInput(len(directions), arr, ctypes.sizeof(INPUT))


def device_name(handle: int) -> str | None:
    size = wt.UINT(0)
    if user32.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, None, ctypes.byref(size)) != 0 or size.value == 0:
        return None
    buf = ctypes.create_unicode_buffer(size.value + 1)
    if user32.GetRawInputDeviceInfoW(handle, RIDI_DEVICENAME, buf, ctypes.byref(size)) <= 0:
        return None
    return buf.value or None


def is_target(handle: int) -> bool | None:
    """None = lookup failed: not cached, the caller keeps the previous verdict."""
    if handle not in device_is_target:
        name = device_name(handle)
        if name is None:
            print(f"wheel device 0x{handle:x}: name lookup failed ({ctypes.get_last_error()})", flush=True)
            return None
        device_is_target[handle] = TARGET in name.upper()
        print(f"wheel device 0x{handle:x}: {'TARGET' if device_is_target[handle] else 'other '} {name}", flush=True)
    return device_is_target[handle]


def install_hook(reason: str) -> bool:
    # New hook first, then drop the old one: no window without a filter. Unhooking a hook Windows already
    # removed just fails, harmlessly.
    new = user32.SetWindowsHookExW(WH_MOUSE_LL, hook, state["hinst"], 0)
    if not new:
        print(f"SetWindowsHookEx failed ({reason}): {ctypes.get_last_error()}", flush=True)
        return False
    old, state["hhook"] = state["hhook"], new
    if old:
        user32.UnhookWindowsHookEx(old)
        stats["rehooks"] += 1
        print(f"hook reinstalled ({reason}), rehooks={stats['rehooks']}", flush=True)
    state["hook_seen"] = time.monotonic()
    return True


def on_raw_input(l_param: int) -> None:
    size = wt.UINT(0)
    user32.GetRawInputData(l_param, RID_INPUT, None, ctypes.byref(size), HEADER)
    buf = ctypes.create_string_buffer(size.value)
    if size.value == 0 or user32.GetRawInputData(l_param, RID_INPUT, buf, ctypes.byref(size), HEADER) != size.value:
        return
    handle = struct.unpack_from("P", buf.raw, 8)[0]
    (button_flags,) = struct.unpack_from("H", buf.raw, WHEEL_OFFSET)
    if not button_flags & RI_MOUSE_WHEEL:
        return
    # The hook precedes WM_INPUT for the same event, so a wheel event with a silent hook means Windows dropped it.
    if time.monotonic() - state["hook_seen"] > HOOK_STALE_S:
        install_hook("hook silent while raw wheel input arrives")
    # handle 0 = injected input (SendInput): it says nothing about the physical mouse in use.
    if handle:
        verdict = is_target(handle)
        if verdict is not None:
            state["last_target"] = verdict


@WNDPROC
def wndproc(hwnd, msg, w_param, l_param):
    if msg == WM_INPUT:
        on_raw_input(l_param)
    elif msg == WM_APP_INJECT:
        pending, inject_queue[:] = list(inject_queue), []
        inject(pending)
        return 0
    elif msg == WM_TIMER and w_param == HOLD_TIMER_ID:
        user32.KillTimer(hwnd, HOLD_TIMER_ID)
        inject(deb.timeout())
        return 0
    elif msg == WM_INPUT_DEVICE_CHANGE:
        # Handles can be reused after a device leaves: drop every cached verdict.
        device_is_target.clear()
    elif msg == WM_POWERBROADCAST and w_param in (PBT_APMRESUMESUSPEND, PBT_APMRESUMEAUTOMATIC):
        install_hook("resume")
        return 1
    return user32.DefWindowProcW(hwnd, msg, w_param, l_param)


def drain_raw_input() -> None:
    # PM_QS_INPUT keeps this from running sent messages, i.e. from re-entering the hook.
    msg = wt.MSG()
    while user32.PeekMessageW(ctypes.byref(msg), None, WM_INPUT, WM_INPUT, PM_REMOVE | PM_QS_INPUT):
        user32.DispatchMessageW(ctypes.byref(msg))


@HOOKPROC
def hook(n_code, w_param, l_param):
    state["hook_seen"] = time.monotonic()
    if n_code == 0 and w_param == WM_MOUSEWHEEL:
        info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
        if not info.flags & LLMHF_INJECTED:
            drain_raw_input()
            if not state["last_target"]:
                stats["other_device"] += 1
            else:
                direction = 1 if ctypes.c_short(info.mouseData >> 16).value > 0 else -1
                d = deb.notch(direction, info.time)
                if d.stop_timer:
                    user32.KillTimer(state["hwnd"], HOLD_TIMER_ID)
                if d.start_timer:
                    user32.SetTimer(state["hwnd"], HOLD_TIMER_ID, HOLD_MS, None)
                if d.inject:
                    # SendInput inside a low-level hook risks the hook timeout: defer to the window procedure.
                    inject_queue.extend(d.inject)
                    user32.PostMessageW(state["hwnd"], WM_APP_INJECT, 0, 0)
                if d.block_current:
                    return 1
    return user32.CallNextHookEx(None, n_code, w_param, l_param)


def main() -> int:
    # Single instance, shared with 04: the logon task and a manual start must not stack two filters.
    mutex = kernel32.CreateMutexW(None, False, "Local\\RazerWheelDebounce")  # kept alive until exit
    if not mutex:
        print(f"CreateMutexW failed: {ctypes.get_last_error()}")
        return 1
    if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
        print("already running")
        return 0
    state["hinst"] = hinst = kernel32.GetModuleHandleW(None)
    wc = WNDCLASSW(lpfnWndProc=wndproc, hInstance=hinst, lpszClassName="WheelDebounceDevice")
    user32.RegisterClassW(ctypes.byref(wc))
    state["hwnd"] = hwnd = user32.CreateWindowExW(0, wc.lpszClassName, None, 0, 0, 0, 0, 0, HWND_MESSAGE, None, hinst, None)
    rid = RAWINPUTDEVICE(0x01, 0x02, RIDEV_INPUTSINK | RIDEV_DEVNOTIFY, hwnd)  # generic desktop / mouse
    if not hwnd or not user32.RegisterRawInputDevices(ctypes.byref(rid), 1, ctypes.sizeof(rid)):
        print(f"raw input registration failed: {ctypes.get_last_error()}")
        return 1
    # Message-only windows get no broadcasts: WM_POWERBROADCAST arrives only through this registration.
    if not user32.RegisterSuspendResumeNotification(hwnd, DEVICE_NOTIFY_WINDOW_HANDLE):
        print(f"suspend/resume notification unavailable ({ctypes.get_last_error()}): staleness check only")
    if not install_hook("start"):
        return 1
    print(f"Wheel debounce active on devices matching '{TARGET}' (window {WINDOW_MS} ms, hold {HOLD_MS} ms, "
          f"compensate {COMPENSATE}). Ctrl+C to stop.", flush=True)
    msg = wt.MSG()
    try:
        while True:
            # A blocking GetMessageW would swallow Ctrl+C until the next input event: wait with a timeout instead.
            user32.MsgWaitForMultipleObjectsEx(0, None, 100, QS_ALLINPUT, MWMO_INPUTAVAILABLE)
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
    except KeyboardInterrupt:
        pass
    finally:
        user32.UnhookWindowsHookEx(state["hhook"])
    print(f"{deb.stats} other_device={stats['other_device']} injected={stats['injected']} rehooks={stats['rehooks']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
