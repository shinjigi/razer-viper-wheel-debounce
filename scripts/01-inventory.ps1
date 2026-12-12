# Inventory of Razer devices (USB VID 1532), drivers and Razer software.
$ErrorActionPreference = 'SilentlyContinue'
"### PnP devices VID_1532"
Get-PnpDevice | Where-Object InstanceId -match 'VID_1532' |
  Select-Object Status, Class, FriendlyName, InstanceId | Format-Table -AutoSize | Out-String -Width 300
"### Signed drivers for Razer devices"
Get-CimInstance Win32_PnPSignedDriver | Where-Object { $_.DeviceID -match 'VID_1532' } |
  Select-Object DeviceName, DriverProviderName, DriverVersion, DriverDate, InfName, DeviceID |
  Format-Table -AutoSize | Out-String -Width 300
"### Third-party Razer driver packages (pnputil)"
pnputil /enum-drivers | Select-String -Context 0,6 -Pattern 'razer' | Out-String -Width 300
"### Installed Razer software"
Get-ItemProperty 'HKLM:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*','HKLM:\Software\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*','HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' |
  Where-Object DisplayName -match 'Razer|Synapse' | Select-Object DisplayName, DisplayVersion, InstallDate | Format-Table -AutoSize | Out-String -Width 300
"### Razer services / processes"
Get-Service | Where-Object { $_.Name -match 'Razer' -or $_.DisplayName -match 'Razer' } | Format-Table Status, Name, DisplayName -AutoSize | Out-String -Width 300
Get-Process | Where-Object Name -match 'Razer|Synapse' | Select-Object Name, Id, Path | Format-Table -AutoSize | Out-String -Width 300
"### Mouse wheel settings (HKCU)"
Get-ItemProperty 'HKCU:\Control Panel\Desktop' | Select-Object WheelScrollLines, WheelScrollChars | Format-List | Out-String
