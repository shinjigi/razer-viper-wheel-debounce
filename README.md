# razer-viper-wheel

Diagnosis and a software workaround for a failing scroll wheel on the Razer Viper V2 Pro: the wheel bounces (a scroll down registers one step up, or the reverse) and drops notches. The project reads the mouse directly over HID, measures the wheel, and filters the bounce on Windows with a low-level mouse hook that only acts on the Razer mouse.

Not affiliated with or endorsed by Razer Inc. "Razer" and "Viper" are trademarks of their owner, used here only to identify the hardware.

## Install (no programming needed)

Windows 10 or 11 only.

1. **Get Python** (free, about 30 MB), if you do not have it yet. Either download it from https://www.python.org/downloads/ and run the installer with the default options, or open a terminal (press `Win`, type `terminal`, press Enter) and run `winget install Python.Python.3.12`.
2. **Download this project**: on the GitHub page click the green **Code** button, then **Download ZIP**. Extract the ZIP into a folder you will keep, for example `Documents\razer-viper-wheel`. The filter runs from that folder: if you move or delete it later, run `uninstall.cmd` first.
3. **Double-click `install.cmd`.** If Windows shows a security warning for a file downloaded from the internet, choose **Run** (or **More info** > **Run anyway**). A window lists what it did and ends with `Running`; press any key to close it.

That is all: the filter is active now, starts by itself at every logon, and restarts within 2 minutes if it ever stops. It acts only on Razer mice (USB vendor id `1532`); other mice are left alone.

- **Check it**: open the [online wheel test](https://shinjigi.github.io/razer-viper-wheel-debounce/wheel-test.html) (or the local `wheel-test.html`) in your browser, pick **Test UP** or **Test DOWN** and scroll only that way. Wrong-direction notches flash red and are counted as reversals. Run it with the filter on and off (`uninstall.cmd`, then `install.cmd` again) to compare.
- **Remove it**: double-click `uninstall.cmd`.
- **Tune it** (optional): run `install.cmd` from a terminal opened in the folder, with options: `install.cmd -HoldMs 100` (how long a reversing notch is held, default 80 ms), `install.cmd -Compensate` (add back one notch for each dropped bounce). Run `install.cmd` again without options to return to the defaults.

## Run from source (developers)

```
python scripts\03-wheel-logger.py 30          # measure the wheel for 30 s -> data\wheel-*.csv
python scripts\replay_debouncer.py            # filter logic: synthetic cases plus a replay of every capture
python scripts\05-wheel-debounce-device.py    # the filter in a console; Ctrl+C stops it
pip install hidapi && python scripts\02-razer-query.py   # firmware, battery, polling rate, DPI over HID
```

`start-debounce.cmd` runs the filter in the background without installing it, until logoff. It and the installer use `pythonw.exe` from the `py` launcher or `PATH`; set the environment variable `RAZER_WHEEL_PYTHONW` (or pass `-Python <path to python.exe>` to the installer) to use another interpreter, such as a conda environment.

## How the filter works

A notch in the direction opposite to the running scroll is held for 80 ms instead of passing at once:

- if the original direction resumes within the hold, the held notch was a bounce and is dropped;
- if a second notch arrives in the new direction, the reversal is deliberate and both notches are released, in order;
- if nothing arrives, the held notch is released late, unless it came less than 120 ms after the end of a scroll run (an end-of-run bounce), in which case it is dropped.

Released notches are re-injected with `SendInput`. The logic lives in `scripts/debouncer.py` (no Win32 code) and is tested by `scripts/replay_debouncer.py`. An optional compensation mode (`-Compensate`) injects one extra notch for each dropped bounce, on the hypothesis that the bounce replaces a real notch; it is off by default.

Limits: notches the encoder never sends cannot be recovered, and applications that read raw input (many games) still see the bounce, because a low-level hook only filters the window-message path.

## Device

| Field | Value | Source |
|---|---|---|
| Model | Razer Viper V2 Pro, P/N RZ01-04390100 | label |
| Rating | 5 V, 200 mA | label |
| USB IDs | `1532:00A6` wireless (dongle), `1532:00A5` wired (USB-C cable) | PnP |
| Firmware | 2.01 = latest published (v2.01.01_r1, 2024-01-24) | HID query + Razer support |
| Polling rate | 1000 Hz | HID query |
| DPI | 3200 (X/Y) | HID query |
| Windows drivers | Microsoft inbox only (`input.inf`, `msmouse.inf`, `hidserv.inf`, 10.0.26100.x); no Razer driver or Synapse installed | `01-inventory` |
| Windows wheel setting | 2 lines per notch (`WheelScrollLines=2`; Windows default is 3) | registry |

### Hardware (TechPowerUp teardown)

- MCU: Nordic nRF52840 (2.4 GHz HyperSpeed; BLE unused).
- Sensor: Focus Pro 30K = PixArt PAW3950.
- **Wheel encoder: mechanical Kailh, 12 mm, gray with a black core.** Middle click: unbranded tactile switch. No tilt, no free-spin.
- Main switches: Razer Optical Gen 3. Shell: Torx T6 screws under the front and rear skates (opening it damages the skates, so have spares ready).
- Battery: Li-ion, up to 90 h at 1000 Hz and 17 h at 8000 Hz, about 4 h for a full charge.

"Driver updated" is not the question here: a HID mouse uses the Windows inbox drivers, and Razer ships no kernel driver for wheel input. Firmware is the only Razer component that matters.

## Documenting the fault for Razer support

Razer technical support answers a wheel complaint with a fixed checklist, so collect it in one go:

- **Video on the test page**, with the filter off (it hides the bounces): run `uninstall.cmd`, record, then `install.cmd` again. On Windows 11, `Win+Shift+R` (Snipping Tool) records a screen region; switch the microphone on before starting, so each physical click is audible and a dropped notch shows as a click with no movement. Record about 30 s per direction; the UP direction bounced more on this unit.
- **Their checks**: compressed air on the wheel, Windows up to date, the dongle plugged directly or on the supplied extension adapter with line of sight, latest firmware (see References), every Razer app closed, another PC. If there is no second PC, another mouse working on the same PC isolates the fault just as well.
- **Their questions**: whether it worked before, when it started, system changes, recent Windows updates, incidents, physical damage (photos of all sides help).
- **Proof of purchase and country/region.**
- Do not open the mouse or spray contact cleaner into it before support agrees: it can be read as tampering.

## Replacing the encoder (out of warranty)

The permanent fix is a new encoder: the old one is worn, not defective by brand, so any genuine part of the right size starts a fresh life. Do it only once the support case is closed.

**What to buy**

- **A mechanical encoder 12 mm high** (the height of the axle hole above the board). The figure comes from the TechPowerUp teardown (Kailh, gray body, black core); it dates from 2022, so measure the original with a caliper before desoldering in case a later production run changed supplier.
- **Not 9 or 11 mm.** Generic size tables found in shops and forums list other models: 9 mm is the original Viper (RZ01-0255) and the Viper Mini, 11 mm the Viper Ultimate. A wrong height misaligns the wheel axle.
- **Like for like or TTC Gold.** The same Kailh 12 mm is the safe match. TTC Gold 12 mm is the usual community replacement, with a slightly firmer step; its better durability is a widespread opinion, not a measured figure. Both makers are Chinese suppliers to the major mouse brands.
- Listings give the axle hole as 1.74 mm; check that the variant ordered is 12 mm, and buy from a seller with many reviews (counterfeits exist). Price: about 2-8 EUR, usually a 2-pack, from the maker's store, AliExpress or Amazon EU.
- An optical encoder does not fit: the board expects a mechanical one.

**Tools**: soldering iron with a fine tip, desoldering braid or pump, flux, a little leaded solder (added to the factory lead-free joints it lowers the melting point and the braid works far better), Torx T6 screwdriver, caliper, spare skates.

**Steps**

1. Peel the front and rear skates; remove the T6 screws underneath.
2. Lift the top shell slowly and look for a cable to the board before separating the halves.
3. Take out the wheel; photograph the encoder orientation and measure its height.
4. Desolder the 3 signal pins and the 2 mounting tabs. The tabs hold the most solder: heat them well and lever one side at a time, never pull. Short passes protect the pads.
5. Fit the new encoder, solder, reinsert the wheel by bending the encoder slightly to one side (PMM instructions).
6. Before closing, run `wheel-test.html` with the filter off (`uninstall.cmd`): 30 s per direction with no reversals. Then close, and keep or remove the filter.

## Scripts

| Script | Purpose |
|---|---|
| `scripts/01-inventory.ps1` | Razer PnP devices, drivers, installed Razer software, wheel registry settings |
| `scripts/02-razer-query.py` | Firmware, serial, battery, polling rate and DPI through the Razer vendor HID feature report (openrazer protocol, transaction id `0x1F`, interface 0) |
| `scripts/03-wheel-logger.py` | Low-level hook (`WH_MOUSE_LL`) that logs every wheel notch to `data/wheel-*.csv` and flags `REVERSAL` (bounce) and `ODD_DELTA`; the anomaly rate counts `REVERSAL` only |
| `scripts/04-wheel-debounce.py` | First, simpler filter: drops a notch that reverses direction within 120 ms of the last accepted one, on every mouse |
| `scripts/05-wheel-debounce-device.py` | The filter in use: hold-on-reversal, applied only while the last wheel event came from a device whose raw-input name contains `VID_1532` (tracked through `WM_INPUT`); reinstalls its hook if Windows drops it (resume, hook timeout). Arguments: `[window_ms=120] [device=VID_1532] [hold_ms=80] [compensate=0\|1]` |
| `scripts/debouncer.py`, `scripts/replay_debouncer.py` | Hold-on-reversal logic used by `05`, and its replay over synthetic cases and every capture |
| `scripts/install-autostart.ps1` | Registers the per-user scheduled task that keeps `05` running (logon + 2-minute watchdog), after stopping any running copy; `-WindowMs`, `-HoldMs`, `-Compensate`, `-Python`, `-Remove` |
| `scripts/_rawinput_probe.py` | Probe that measured the order of the hook and `WM_INPUT` for the same event |
| `scripts/pdf2txt.py` | Text extraction from the master guide |
| `wheel-test.html` | Browser test: pick the expected direction, an endless numbered tape moves one row per notch, each row marked by a shape cycling over five and a hue advancing one rainbow step per notch (smooth scrolling reads as a continuous gradient, a reversal as a visible break, easy to follow on a video), wrong-direction notches flash red; anomaly rate and mean interval over the last 10, the last 25 and all events; CSV export |

## References

- Master guide (not redistributed here): https://dl.razerzone.com/master-guides/RazerSynapse3/VIPERV2PRO-000000165-en.pdf
- Razer support, downloads: https://mysupport.razer.com/app/answers/detail/a_id/6385
- Firmware updater for RZ01-04390 (v2.01.01_r1, 2024-01-24; no wheel fix in its release notes): https://mysupport.razer.com/app/answers/detail/a_id/6110
- Teardown: https://www.techpowerup.com/review/razer-viper-v2-pro/4.html
- Opening the shell and refitting the wheel (PMM kit instructions for the Viper V2): https://pmm.gg/pages/viper-v2-kit-instructions
- Encoder replacement procedure on a similar Razer mouse (iFixit, DeathAdder V3 Pro): https://www.ifixit.com/Guide/Razer+DeathAdder+V3+Pro+Encoder+Replacement/199552
- TTC encoder, maker's store: https://ttcswitches.com/products/ttc-encoder
- Protocol: https://github.com/openrazer/openrazer

## Findings log

- 2026-12-12: firmware current, inbox drivers healthy (wireless interfaces `OK`; the wired PID shows `Unknown` only because the cable is unplugged). Software does not explain the fault.
- 2026-12-12, symptom: the wheel often stops registering (or registers poorly). It comes back after the mouse is turned over and the wheel is rolled hard against the desk. Matches the known failure of Razer mechanical encoders (Razer Insider thread "Razer viper v2 pro scroll wheel problem"): oxidised or dirty wiper contacts, or a worn detent, or wheel axle play. Rolling scrubs the contacts, so the fix is temporary. Not dirt on the sensor and not a driver problem.
- Hardware options in order: (1) contact cleaner (DeoxIT D5 or isopropyl) sprayed into the encoder; (2) replace the encoder (Kailh, 12 mm, needs desoldering).
- 2026-12-12: `wheel-test.html` shows the bounce mostly in the UP direction (scroll up registers a down notch): one encoder track is worn more than the other.
- 2026-12-12 15:12: 30 s capture `data/wheel-20261212-151204.csv` while the fault was active: 197 notches (161 down, 36 up; the 6.1-9.5 s up run was deliberate). 1 REVERSAL (down notch 47 ms into an up run), 1.5% anomaly rate. Dropped notches are invisible to an event logger; a video is the evidence for those.
- 2026-12-12 15:41-15:43, joint test (logger and `wheel-test.html` at the same time, 20 s per direction): logger `data/wheel-20261212-154142.csv` down 231 notches / 1 opposite, `data/wheel-20261212-154237.csv` up 227 / 0 opposite; page down 312 notches / 1 inversion, up 300 / 1 inversion (the page ran ~27 s, longer than the logger, hence the higher totals). The fault was in a quiet phase (~0.3%). A `BURST` metric (two notches at dt 0) was removed as an artefact: the hook timestamp has ~15.6 ms resolution and genuine fast spins go below 8 ms.
- 2026-12-12: filter logic changed to hold-on-reversal (hold 80 ms): the 15:41 capture showed a bounce on restarting after a 281 ms pause, which the 120 ms window let through. Replay: both recorded bounces dropped, all deliberate reversals kept. Compensation (`-Compensate`) stays off until more captures confirm that a bounce replaces a real notch.
- 2026-12-13: correction to the 15:12 entry: the reversal rate is 0.5% (1 of 197 notches), not 1.5%; the 1.5% also counted the 2 `BURST` rows, later found to be artefacts. The three reference captures still carry `BURST` labels in their `anomaly` column (2, 34 and 18 rows): ignore them, only `REVERSAL` is a bounce. Measured rate on 2026-12-12: 0-0.5% per capture.
- 2026-12-15, `wheel-test.html` with the filter off: Test DOWN 3 reversals in 96 notches (3.1%), Test UP 19 in 147 (12.9%) in 17 s. The fault has worsened sharply in three days and still favours the UP direction. Compressed air on the wheel brought no improvement; another mouse on the same PC shows no reversals, so the PC is ruled out.
- 2026-12-17: encoder size checked again, since forum answers quote 9 mm: that figure belongs to the original Viper (RZ01-0255). For the V2 Pro the only measured source is the TechPowerUp teardown, 12 mm Kailh; no report of a later supplier change was found. The repair procedure is now in "Replacing the encoder".

## License

MIT, see `LICENSE`.
