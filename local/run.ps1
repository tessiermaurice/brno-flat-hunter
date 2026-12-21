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
$repo = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$base = Split-Path $repo -Parent
$log = Join-Path $base "bot.log"
$envFile = Join-Path $base "mail.env"

function Write-Log($text) {
    Add-Content -Path $log -Value ("{0} {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm"), $text) -Encoding utf8
}

if (Test-Path $envFile) {
    foreach ($line in Get-Content $envFile -Encoding utf8) {
        $line = $line.Trim()
        if (-not $line -or $line.StartsWith("#") -or -not $line.Contains("=")) { continue }
        $key, $value = $line.Split("=", 2)
        Set-Item -Path ("Env:" + $key.Trim()) -Value $value.Trim()
    }
}
$env:PYTHONIOENCODING = "utf-8"

Set-Location $repo
git pull --rebase --quiet 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Log "could not get the latest version from GitHub; scanning with the copy on disk" }

$out = & python run.py scan 2>&1 | Out-String
$code = $LASTEXITCODE
$summary = ($out -split "`n" | Where-Object { $_ -match "sources:|failed|not sent|every channel" }) -join " "
Write-Log ("scan exit={0} {1}" -f $code, $summary.Trim())

git add data docs
git diff --cached --quiet
if ($LASTEXITCODE -ne 0) {
    git -c user.name="flat-hunter" -c user.email="flat-hunter@users.noreply.github.com" commit --quiet -m "update listings" | Out-Null
    git pull --rebase --quiet 2>&1 | Out-Null
    git push --quiet 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Write-Log "could not save to GitHub; it will be pushed with the next run" }
}
