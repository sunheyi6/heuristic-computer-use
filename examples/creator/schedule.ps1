[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$Config,
    [Parameter(Mandatory=$true)][string]$Out,
    [string]$At = "09:00",
    [string]$TaskName = "HCU-Creator-Daily",
    [string]$Python = (Get-Command python.exe -ErrorAction Stop).Source,
    [switch]$Update
)
$ErrorActionPreference = "Stop"
$entry = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot "daily.py")).Path
$settingsPath = (Resolve-Path -LiteralPath $Config).Path
$destination = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Out)
$windowless = (Resolve-Path -LiteralPath (Join-Path (Split-Path -Parent $Python) "pythonw.exe")).Path
$time = [DateTime]::ParseExact($At,"HH:mm",[Globalization.CultureInfo]::InvariantCulture)
$owner = [Security.Principal.WindowsIdentity]::GetCurrent().Name
$description = "HCU creator daily report. Runs local Python without an AI client."
$existing = Get-ScheduledTask -TaskName $TaskName -TaskPath "\" -ErrorAction SilentlyContinue
if ($existing -and (!$Update -or $existing.Description -ne $description)) {
    throw "Task exists. Use -Update only to upgrade this HCU report."
}
$arguments = '-E -B -S -X utf8 "{0}" --config "{1}" --out "{2}"' -f $entry, $settingsPath, $destination.TrimEnd('\')
$action = New-ScheduledTaskAction -Execute $windowless -Argument $arguments -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $time
$principal = New-ScheduledTaskPrincipal -UserId $owner -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 10) -RestartCount 2 -RestartInterval (New-TimeSpan -Minutes 15)
Register-ScheduledTask -TaskName $TaskName -TaskPath "\" -Description $description -Action $action -Trigger $trigger -Settings $settings -Principal $principal -Force:$Update.IsPresent |
    Select-Object TaskName, State
