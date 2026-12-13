# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Purpose

Diagnosis and a Windows software workaround for a failing mechanical scroll-wheel encoder on the Razer Viper V2 Pro: the wheel bounces (a scroll down registers one step up) and drops notches. `README.md` holds the end-user install guide, the device sheet, hardware notes and the dated **Findings log**: append to it, never rewrite past entries. The README install steps target non-technical users: keep them working by double-click (`install.cmd` / `uninstall.cmd`) and update them whenever the installer changes.

**Public repository.** `private/` is git-ignored and is a separate local git repository holding the owner's personal records (serial number, purchase and warranty data, the Razer support case, the copyrighted manual, the pre-publication history). Never copy anything from it into tracked files, and redact the serial number from any new `02-razer-query` snapshot before committing it.

## Commands

No build. Windows only (Win32 APIs via `ctypes`), Python 3.9+; the filter and the logger use the standard library only, `02-razer-query.py` needs `hidapi` and `pdf2txt.py` needs `pypdf`. The owner runs them from the conda env `claude_env`:

```
pwsh -NoProfile -File scripts/01-inventory.ps1                                   # PnP devices, drivers, Razer software, wheel registry
conda run -n claude_env python scripts/02-razer-query.py                         # firmware, serial, battery, polling, DPI
conda run --no-capture-output -n claude_env python scripts/03-wheel-logger.py 60 # measure the wheel for N seconds -> data/wheel-*.csv
python scripts/replay_debouncer.py                                               # the only test: synthetic cases + replay of every capture
start-debounce.cmd [window_ms] [device] [hold_ms] [compensate]                   # 05 in the background, no install
install.cmd [-HoldMs 100] [-Compensate] [-Python <python.exe>]                   # per-user scheduled task 'Razer wheel debounce'
uninstall.cmd
```

The installer and `start-debounce.cmd` resolve `pythonw.exe` from `-Python`, then `RAZER_WHEEL_PYTHONW`, then the `py` launcher (`pyw` in the .cmd), then `PATH` (the owner sets `RAZER_WHEEL_PYTHONW` to the `claude_env` pythonw). `install.cmd` runs Windows PowerShell 5.1 with `-ExecutionPolicy Bypass`, so `install-autostart.ps1` must stay 5.1-compatible and ASCII-only (5.1 reads a BOM-less script as ANSI).

`--no-capture-output` is required for the interactive scripts, otherwise conda buffers all output until exit.

## Architecture and traps

- **USB IDs**: `1532:00A6` = wireless through the dongle (normal use), `1532:00A5` = wired over USB-C (only while charging). The wired PID shows `Unknown` in PnP whenever the cable is unplugged: that is not a fault.
- **`02-razer-query.py`**: Razer vendor protocol as reverse-engineered by openrazer. 90-byte feature report, report id `0x00` prepended (91 bytes on the wire), transaction id `0x1F`, XOR CRC over bytes 2..87 at byte 88. Only **interface 0** answers; every interface 1/2 collection fails with "read error" and that is expected. Status byte `0x02` = success. Add commands to the `COMMANDS` table as `(class, id, data_size)`.
- **`03` and `04` share one design**: a `WH_MOUSE_LL` hook with a **non-blocking `PeekMessageW` + sleep loop** (`05` waits in `MsgWaitForMultipleObjectsEx` with a 100 ms timeout instead: no polling latency, Ctrl+C still lands within 100 ms). A blocking `GetMessageW` stops Ctrl+C from working until the next input event, so do not go back to it. Hook tick deltas are masked with `& 0xFFFFFFFF` (the tick wraps every 49.7 days). `04` swallows an event by returning `1` from the hook. It compares against the last *accepted* notch, so a burst of bounces cannot flip the reference direction. It ignores injected events (`LLMHF_INJECTED`). It cannot recover notches the encoder never sends.
- **`05` (device-aware)**: `scripts/_rawinput_probe.py` proved that the hook runs ~0.1 ms BEFORE `WM_INPUT` for the same event, and that hook-blocked events still produce raw input. The hook drains the already queued `WM_INPUT` before deciding, so it never lags behind its own message loop, but the raw input of the event being judged normally does not exist yet: `05` still judges each notch by the device of the PREVIOUS wheel event (the first notch after switching mouse can be misjudged), and neither `04` nor `05` protects raw-input consumers such as many games. Re-injecting accepted notches would make per-device exact but would double every notch in raw-input apps: rejected. A failed device-name lookup is not cached (the event keeps the previous verdict); the cache is cleared on `WM_INPUT_DEVICE_CHANGE` (`RIDEV_DEVNOTIFY`).
- **Self-healing hook (`05`)**: Windows silently removes a low-level hook whose call exceeds `LowLevelHooksTimeout` (sleep/resume, load). `05` reinstalls it when raw wheel input arrives while the hook has been silent for > 2 s, and on resume through `RegisterSuspendResumeNotification` (a message-only window gets no `WM_POWERBROADCAST` broadcast). Verified with injected input and a posted resume message; a real sleep/resume and a real timeout were not reproduced.
- **Autostart**: a per-user scheduled task, not a service (session 0 cannot hook the user's desktop input). Task Scheduler's restart-on-failure does not cover a process that dies after starting, and a repetition on the logon trigger only starts at the next real logon, so the task has a second time trigger repeating every 2 min with `IgnoreNew`. `05` and `04` hold the same mutex `Local\RazerWheelDebounce`, so any duplicate exits ("already running"; `04` refuses while the task's `05` runs). Verified: killed filter relaunched in 105 s, one instance. The installer stops the task and kills every `python(w).exe` running `05` before registering or removing, so a new `-WindowMs` or `-Remove` takes effect at once; the task runs at priority 4 (normal; the default 7 is below normal, which risks the hook timeout under load). After changing `05`, re-run the installer.
- **Debounce logic** lives in `scripts/debouncer.py` (no Win32): hold-on-reversal, see its docstring. Change it there and run `$PYTHON scripts/replay_debouncer.py`: synthetic cases must all be `ok`, and every `data/wheel-*.csv` capture is replayed so the effect on real bounces is visible. `05` only wires it to the hook, a `SetTimer` for the hold and `SendInput` (posted to the window procedure, never called inside the hook) for released or compensating notches. Compensation (one extra notch per dropped bounce) is OFF by default: one capture (15:12) suggests the bounce replaces a real notch, not yet confirmed.
- `data/01-*.txt` and `data/02-*.txt` are committed snapshots. `data/wheel-*.csv` is git-ignored measurement output, except the `data/wheel-20261212-*.csv` reference captures, force-added (`git add -f`) on purpose so the replay has real bounces to test against. New captures stay ignored unless they show something new.
- The official manual is not redistributed (Razer copyright): the README links it, the owner's copy lives in `private/manual/`.

## Conventions

- Line endings are mixed: some working-tree files are LF, others CRLF (`git ls-files --eol`); `core.autocrlf=true` stores LF in the index either way. Keep each file's existing endings: edit with the Edit tool or a script that preserves them. `sed -i` is blocked by a hook on CRLF targets.
- Public GitHub repository `shinjigi/razer-viper-wheel-debounce`. Commit message format: `[RazerViperWheel][#J-10010] Wheel diagnostics - <message>` (personal Jira project `RAZER`, id 10010; RAZER-1 = diagnostics and filter, RAZER-2 = warranty case; commits before 2026-12-13 carry `#999999`). Stage explicit paths, never a directory, and check `git diff --cached` for personal data before every commit.
