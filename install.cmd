@echo off
rem Double-click to install: the wheel filter starts now and at every logon. Run uninstall.cmd to remove it.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\install-autostart.ps1" %*
pause
