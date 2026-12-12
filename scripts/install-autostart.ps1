# Registers (or with -Remove deletes) a per-user scheduled task that runs the Razer-only wheel debounce
# at logon, in the user's interactive session, relaunching it within 2 minutes if it dies. A Windows service cannot do this:
# services run in session 0 and a low-level mouse hook there never sees the user's desktop input.
param([int]$WindowMs = 120, [int]$HoldMs = 80, [switch]$Compensate, [string]$Python = '', [switch]$Remove)
$ErrorActionPreference = 'Stop'

# pythonw.exe (no console window) next to the interpreter that -Python, RAZER_WHEEL_PYTHONW, the py launcher
# or PATH points to. python.org installs add the py launcher but not always PATH, hence the order.
function Resolve-Pythonw {
    $candidates = @()
    if ($Python) { $candidates += $Python }
    if ($env:RAZER_WHEEL_PYTHONW) { $candidates += $env:RAZER_WHEEL_PYTHONW }
    foreach ($c in $candidates) {
        if (Test-Path $c -PathType Leaf) { return (Join-Path (Split-Path $c -Parent) 'pythonw.exe') }
    }
    foreach ($exe in @('py', 'python')) {
        if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
        $prefix = & $exe -c "import sys; print(sys.exec_prefix if sys.version_info >= (3, 9) else '')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $prefix) {
            $pyw = Join-Path $prefix.Trim() 'pythonw.exe'
            if (Test-Path $pyw) { return $pyw }
        }
    }
    return $null
}
$taskName = 'Razer wheel debounce'
$user = "$env:USERDOMAIN\$env:USERNAME"

# Superseded by the task: a leftover Startup shortcut would only start a second (mutex-refused) instance.
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Razer wheel debounce.lnk'
Remove-Item $lnk -ErrorAction SilentlyContinue

# A running filter keeps its old -WindowMs (and survives -Remove) until killed: stop the task and every copy,
# including one started by start-debounce.cmd. Filtering on the process name spares shells that merely mention the script.
if (Get-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue) {
    Stop-ScheduledTask -TaskName $taskName -ErrorAction SilentlyContinue
}
$running = Get-CimInstance Win32_Process -Filter "Name = 'pythonw.exe' OR Name = 'python.exe'" |
    Where-Object { $_.CommandLine -match '05-wheel-debounce-device\.py' }
foreach ($p in $running) {
    Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    "stopped $($p.Name) $($p.ProcessId)"
}
if ($running) { Wait-Process -Id $running.ProcessId -Timeout 5 -ErrorAction SilentlyContinue }

if ($Remove) {
    Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction SilentlyContinue
    "removed task '$taskName'"
    return
}

$pythonw = Resolve-Pythonw
if (-not $pythonw -or -not (Test-Path $pythonw)) {
    Write-Host 'Python 3.9 or newer was not found. Install it from https://www.python.org/downloads/ (or run: winget install Python.Python.3.12), then run install.cmd again.' -ForegroundColor Red
    exit 1
}
"using $pythonw"

$root = Split-Path $PSScriptRoot -Parent
$action = New-ScheduledTaskAction -Execute $pythonw `
    -Argument "`"$root\scripts\05-wheel-debounce-device.py`" $WindowMs VID_1532 $HoldMs $([int][bool]$Compensate)" -WorkingDirectory $root
# RestartCount only covers a failed START, not a process that dies later, and a repetition on the logon
# trigger only begins at the next real logon (both verified 2026-12-12). A separate time trigger repeating
# every 2 minutes, with no end, relaunches a dead filter; IgnoreNew and the script's mutex refuse duplicates.
$trigger = @(
    New-ScheduledTaskTrigger -AtLogOn -User $user
    New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 2)
)
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
# Task default priority 7 = below-normal process: under load the hook then risks LowLevelHooksTimeout. 4 = normal.
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -Priority 4
Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $taskName
Start-Sleep -Seconds 3
Get-ScheduledTask -TaskName $taskName | Select-Object TaskName, State | Format-Table -AutoSize | Out-String
