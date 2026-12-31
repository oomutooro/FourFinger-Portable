# The separate, limited task only exports paper totals. Never start or stop the scanner here.
param([ValidateSet('Install','Status','Stop')][string]$Action = 'Status')
$ErrorActionPreference = 'Stop'
$name = 'FourFingerPaperSummary'
$python = Join-Path $PSScriptRoot 'runtime\pythonw.exe'
$scriptPath = Join-Path $PSScriptRoot 'phone_monitor.py'
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing -and ($existing.Actions.Count -ne 1 -or $existing.Actions[0].Execute -ne $python)) {
    throw 'A different installation owns this task.'
}
if ($Action -eq 'Stop') {
    if ($existing) {
        Disable-ScheduledTask -TaskName $name | Out-Null
        Stop-ScheduledTask -TaskName $name
    }
    Write-Output 'Summary publishing disabled. Paper trading is unchanged.'
    return
}
if ($Action -eq 'Install') {
    Get-Command git.exe -ErrorAction Stop | Out-Null
    $worker = Get-ScheduledTask -TaskName FourFingerPaperWeek
    if ($worker.State -ne 'Running' -or $worker.Actions[0].Execute -ne $python) {
        throw 'Only install on the active office worker.'
    }
    $end = [long](Get-Content -LiteralPath (Join-Path $PSScriptRoot 'trial\state.json') -Raw | ConvertFrom-Json).end
    $expiry = [DateTimeOffset]::FromUnixTimeSeconds($end).LocalDateTime.AddMinutes(15)
    $first = (Get-Date).AddSeconds(20)
    if ($first -ge $expiry) { throw 'Trial has ended.' }
    $taskAction = New-ScheduledTaskAction -Execute $python -Argument ('-B "' + $scriptPath + '" --publish --until ' + $end) -WorkingDirectory $PSScriptRoot
    $trigger = New-ScheduledTaskTrigger -Once -At $first -RepetitionInterval (New-TimeSpan -Minutes 5) -RepetitionDuration ($expiry - $first)
    $trigger.EndBoundary = $expiry.ToString('yyyy-MM-ddTHH:mm:ss')
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 4) -MultipleInstances IgnoreNew -DeleteExpiredTaskAfter (New-TimeSpan -Hours 1)
    $principal = New-ScheduledTaskPrincipal -UserId ([Security.Principal.WindowsIdentity]::GetCurrent().Name) -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $name -Action $taskAction -Trigger $trigger -Settings $settings -Principal $principal -Force -Description 'Publish public paper totals every five minutes through trial end plus 15 minutes for the final summary.' | Out-Null
}
$task = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($task) {
    $task | Select-Object TaskName, State
    $task | Get-ScheduledTaskInfo | Select-Object LastRunTime, LastTaskResult, NextRunTime | Format-List
} else { Write-Output 'No temporary monitor task installed.' }
