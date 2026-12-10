# Installs the WSL keep-alive for the dsm-shai cluster (run once from Windows PowerShell, or from WSL via powershell.exe).
#
# Why: WSL powers the Debian distro off when its last login session closes. That stops systemd, and with it k3s and
# every pod (2026-12-09 19:19 CST: the whole cluster restarted, squid and the Istio mesh needed recovery). A process
# started with `wsl.exe --exec` is a session, so `sleep infinity` keeps the distro running from logon onward.
#
# Usage: powershell.exe -NoProfile -ExecutionPolicy Bypass -File windows\install-keepalive.ps1 -Distro Debian -User dsm0014
# Remove: Unregister-ScheduledTask -TaskName WSL-Debian-KeepAlive -Confirm:$false
param(
    [string]$Distro = "Debian",
    [string]$User = "dsm0014",
    [string]$WindowsUser = $env:USERNAME,
    [string]$TaskName = "WSL-Debian-KeepAlive"
)

$action = New-ScheduledTaskAction -Execute "wsl.exe" -Argument "-d $Distro -u $User --exec /bin/sleep infinity"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $WindowsUser
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew `
    -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger -Settings $settings `
    -Description "Holds the $Distro WSL distro open so k3s and the dsm-shai cluster do not power off when the last login session closes." `
    -RunLevel Limited -Force | Out-Null
Start-ScheduledTask -TaskName $TaskName
Get-ScheduledTask -TaskName $TaskName | Select-Object TaskName, State | Format-Table -AutoSize | Out-String
