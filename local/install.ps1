# Sets the bot up on this laptop. Run once:
#   powershell -ExecutionPolicy Bypass -File local\install.ps1
# Safe to run again: it updates the bot's copy and replaces the scheduled task.
$base = "C:\brno-flat-hunter-local"
$repo = Join-Path $base "repo"
$task = "Brno flat bot"

New-Item -ItemType Directory -Force $base | Out-Null
if (-not (Test-Path (Join-Path $repo ".git"))) {
    git clone --quiet https://github.com/tessiermaurice/brno-flat-hunter.git $repo
} else {
    git -C $repo pull --rebase --quiet
}

$envFile = Join-Path $base "mail.env"
if (-not (Test-Path $envFile)) {
    Set-Content -Path $envFile -Encoding utf8 -Value @'
# Email settings for the flat bot. Fill in the three lines, save, close.
# This file stays on this laptop; it is never put in the repo.
SMTP_USER=
SMTP_PASSWORD=
MAIL_TO=
'@
}

# Every hour from 07:00 to 23:00 while the laptop is on. A run missed while it was
# off or asleep happens as soon as it is back. The email goes out with the first
# run at or after digest_hour (config.toml).
$action = New-ScheduledTaskAction -Execute "powershell.exe" `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$repo\local\run.ps1`""
$trigger = New-ScheduledTaskTrigger -Daily -At 07:00
$hourly = New-ScheduledTaskTrigger -Once -At 07:00 -RepetitionInterval (New-TimeSpan -Hours 1) -RepetitionDuration (New-TimeSpan -Hours 16)
$trigger.Repetition = $hourly.Repetition
# Keep a run that is still going at 23:00, and keep 07:00 local all year (no UTC "Z",
# which would shift the hours by one in summer time).
$trigger.Repetition.StopAtDurationEnd = $false
$trigger.StartBoundary = (Get-Date "07:00").ToString("s")
# -WakeToRun: a laptop asleep at run time wakes up for it (needs wake timers allowed:
#   powercfg /setacvalueindex SCHEME_CURRENT SUB_SLEEP RTCWAKE 1, same with /setdcvalueindex).
$settings = New-ScheduledTaskSettingsSet -WakeToRun -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 50) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $task -Action $action -Trigger $trigger -Settings $settings -Force `
    -Description "Scans for Brno flats every hour and emails the daily summary" | Out-Null
Write-Output "Done. Scheduled task '$task' runs every hour from 07:00 to 23:00."
Write-Output "Email settings: $envFile"
