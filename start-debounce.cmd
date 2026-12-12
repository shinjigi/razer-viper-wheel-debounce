@echo off
rem Runs the wheel filter in the background (no window) until logoff. Arguments: [window_ms] [device] [hold_ms] [compensate].
rem Stop it from Task Manager (pythonw.exe). Interpreter: %RAZER_WHEEL_PYTHONW% if set, else the pyw launcher, else pythonw.exe from PATH.
set "PYW=%RAZER_WHEEL_PYTHONW%"
if not defined PYW where pyw.exe >nul 2>&1 && set "PYW=pyw.exe"
if not defined PYW set "PYW=pythonw.exe"
start "" "%PYW%" "%~dp0scripts\05-wheel-debounce-device.py" %*
