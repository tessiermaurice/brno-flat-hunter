# One scan on this laptop, run every hour by Windows Task Scheduler (see install.ps1).
#
# Folder layout (outside your normal working copy, so the bot never touches your work):
#   C:\brno-flat-hunter-local\mail.env   your email settings, never in the repo
#   C:\brno-flat-hunter-local\bot.log    one line per run
#   C:\brno-flat-hunter-local\repo\      the bot's own copy of the repo (this file is in it)
#
# Each run: get the latest code and settings from GitHub, scan, send the email if due,
# then save the new listings and page back to GitHub.
$ErrorActionPreference = "Continue"
$base = "C:\brno-flat-hunter-local"
$repo = Join-Path $base "repo"
$log = Join-Path $base "bot.log"
$envFile = Join-Path $base "mail.env"

# Only ever run inside the bot's own copy: never in your working copy, where it would
# commit and push on whatever branch you have open.
$here = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path.TrimEnd("\")
if ($here -ne $repo) {
    Write-Output "This script only runs from $repo (the bot's own copy). Use local\install.ps1 to set it up."
    exit 1
}

[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

# The task may have just woken the laptop from sleep: keep it awake until this run is
# done (Windows lets it sleep again afterwards), and give Wi-Fi up to 3 minutes to reconnect.
Add-Type -Namespace FlatBot -Name Power -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint flags);'
[void][FlatBot.Power]::SetThreadExecutionState([uint32]"0x80000001")   # continuous + system required
for ($i = 0; $i -lt 36; $i++) {
    $tcp = New-Object System.Net.Sockets.TcpClient
    try { if ($tcp.ConnectAsync("github.com", 443).Wait(4000)) { $tcp.Close(); break } } catch { }
    $tcp.Close(); Start-Sleep 5
}
$env:PYTHONIOENCODING = "utf-8"

function Write-Log($text) {
    Add-Content -Path $log -Value ("{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $text) -Encoding utf8
}

# Bring the bot's copy in line with GitHub. Its own unsaved commits go on top of what is
# there; if that clashes (something else saved listings at the same time), GitHub's
# version wins and this run's listings are read again next run. It never gets stuck.
function Sync-Repo {
    git rebase --abort 2>&1 | Out-Null
    git pull --rebase --quiet 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) { return $true }
    git rebase --abort 2>&1 | Out-Null
    git fetch --quiet origin 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Log "offline: could not reach GitHub"; return $false }
    git reset --hard --quiet origin/main 2>&1 | Out-Null
    Write-Log "GitHub had other changes; took GitHub's version"
    return $true
}

if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile -Encoding utf8) {
        $line = $line.Trim()
        if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) { continue }
        $key, $value = $line.Split("=", 2)
        Set-Item -Path ("Env:" + $key.Trim()) -Value $value.Trim().Trim('"')
    }
}

Set-Location $repo
# A run that was cut off (laptop asleep or shut) can leave half-written files: drop them.
git checkout --quiet -- data docs 2>&1 | Out-Null
$null = Sync-Repo

$out = & python run.py scan 2>&1 | Out-String
$code = $LASTEXITCODE
$summary = ($out -split "`n" | Where-Object { $_ -match "sources:|failed|not sent|every channel" }) -join " "
Write-Log ("scan exit={0} {1}" -f $code, $summary.Trim())

git add data docs
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git -c user.name="flat-hunter" -c user.email="flat-hunter@users.noreply.github.com" commit --quiet -m "update listings" | Out-Null
    if (Sync-Repo) {
        git push --quiet 2>&1 | Out-Null
        if ($LASTEXITCODE -ne 0) { Write-Log "could not save to GitHub; it is kept and sent with the next run" }
    }
}
