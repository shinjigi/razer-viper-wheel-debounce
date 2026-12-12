"""Log every mouse-wheel event via a low-level hook and flag encoder anomalies.

Usage: 03-wheel-logger.py [seconds=60]; Ctrl+C stops early. Writes data/wheel-<timestamp>.csv and prints a summary.
Anomalies:
  REVERSAL  direction flips within REVERSAL_MS while scrolling one way (encoder bounce)
  ODD_DELTA delta not a multiple of 120 (should never happen on a notched wheel)
No "double step" flag: MSLLHOOKSTRUCT.time has the ~15.6 ms system tick resolution (dt=0 only means the same
tick) and genuine fast spins go below 8 ms anyway. dt_ms stays in the CSV.
"""
import csv
import ctypes
import ctypes.wintypes as wt
import datetime as dt
import pathlib
import sys
import time

REVERSAL_MS = 120
DURATION_S = int(sys.argv[1]) if len(sys.argv) > 1 else 60
PM_REMOVE = 0x0001

WH_MOUSE_LL = 14
WM_MOUSEWHEEL = 0x020A
WM_MOUSEHWHEEL = 0x020E
WM_MBUTTONDOWN = 0x0207
LLMHF_INJECTED = 0x01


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

out_dir = pathlib.Path(__file__).resolve().parent.parent / "data"
out_dir.mkdir(exist_ok=True)
out_path = out_dir / f"wheel-{dt.datetime.now():%Y%m%d-%H%M%S}.csv"
fh = open(out_path, "w", newline="", encoding="utf-8")
writer = csv.writer(fh)
writer.writerow(["tick_ms", "dt_ms", "axis", "delta", "injected", "anomaly"])

state = {"last_t": None, "last_dir": 0, "run": 0}
stats = {"events": 0, "up": 0, "down": 0, "REVERSAL": 0, "ODD_DELTA": 0, "mclick": 0}


@HOOKPROC
def hook(n_code, w_param, l_param):
    if n_code == 0 and w_param in (WM_MOUSEWHEEL, WM_MOUSEHWHEEL, WM_MBUTTONDOWN):
        info = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
        if w_param == WM_MBUTTONDOWN:
            stats["mclick"] += 1
            writer.writerow([info.time, "", "mclick", 0, info.flags & LLMHF_INJECTED, ""])
        else:
            delta = ctypes.c_short(info.mouseData >> 16).value
            t = info.time
            d_ms = "" if state["last_t"] is None else (t - state["last_t"]) & 0xFFFFFFFF  # tick wraps at 49.7 days
            direction = 1 if delta > 0 else -1
            anomalies = []
            if delta % 120:
                anomalies.append("ODD_DELTA")
            if (d_ms != "" and d_ms < REVERSAL_MS and state["last_dir"] and direction != state["last_dir"]
                    and state["run"] >= 2):
                anomalies.append("REVERSAL")
            state["run"] = state["run"] + 1 if direction == state["last_dir"] else 1
            state["last_t"], state["last_dir"] = t, direction
            stats["events"] += 1
            stats["up" if delta > 0 else "down"] += 1
            for a in anomalies:
                stats[a] += 1
            axis = "v" if w_param == WM_MOUSEWHEEL else "h"
            writer.writerow([t, d_ms, axis, delta, info.flags & LLMHF_INJECTED, "|".join(anomalies)])
            if anomalies:
                print(f"  !! {'|'.join(anomalies):18s} delta={delta:+5d} dt={d_ms} ms", flush=True)
    return user32.CallNextHookEx(None, n_code, w_param, l_param)


def main() -> int:
    hhook = user32.SetWindowsHookExW(WH_MOUSE_LL, hook, kernel32.GetModuleHandleW(None), 0)
    if not hhook:
        print(f"SetWindowsHookEx failed: {ctypes.get_last_error()}")
        return 1
    print(f"Logging to {out_path}\nScroll slowly, one notch at a time, in ONE direction. Stops after {DURATION_S}s (Ctrl+C earlier).")
    # PeekMessage loop: a blocking GetMessageW would swallow Ctrl+C until the next input event.
    deadline = time.monotonic() + DURATION_S
    msg = wt.MSG()
    try:
        while time.monotonic() < deadline:
            while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_REMOVE):
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            time.sleep(0.002)
    except KeyboardInterrupt:
        pass
    finally:
        user32.UnhookWindowsHookEx(hhook)
        fh.close()
    print("\nSUMMARY", stats)
    if stats["events"]:
        print(f"anomaly rate (REVERSAL): {100 * stats['REVERSAL'] / stats['events']:.1f}% of {stats['events']} notches")
    return 0


if __name__ == "__main__":
    sys.exit(main())
