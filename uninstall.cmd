@echo off
rem Double-click to stop the wheel filter and remove it from logon.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install-autostart.ps1" -Remove
pause
