# Asks for your Gmail address and app password, checks them with Gmail, and saves them
# in C:\brno-flat-hunter-local\mail.env only if Gmail accepts them. Then sends a test email.
#   powershell -ExecutionPolicy Bypass -File local\set-mail.ps1
$envFile = "C:\brno-flat-hunter-local\mail.env"
$py = @'
import smtplib, sys
from email.mime.text import MIMEText
user, pw, to = sys.argv[1], sys.stdin.readline().strip().replace(' ', ''), sys.argv[2]
try:
    s = smtplib.SMTP_SSL('smtp.gmail.com', 465, timeout=30)
except Exception as e:
    print('ERROR ' + str(e)); sys.exit()
try:
    s.login(user, pw)
except Exception:
    # Gmail answers a wrong password with 535 and then often just hangs up.
    print('REFUSED'); sys.exit()
try:
    with s:
        m = MIMEText('The flat bot on your laptop can send you email. The daily summary comes at 07:00.', 'plain', 'utf-8')
        m['Subject'], m['From'], m['To'] = 'Brno flats: test email', user, to
        s.send_message(m)
    print('OK')
except smtplib.SMTPAuthenticationError:
    print('REFUSED')
except Exception as e:
    print('ERROR ' + str(e))
'@

Write-Host ""
Write-Host "Brno flat bot - email setup" -ForegroundColor Cyan
Write-Host "Make a new app password first: https://myaccount.google.com/apppasswords"
Write-Host ""
while ($true) {
    $user = (Read-Host "Gmail address you made the app password in").Trim()
    $to = (Read-Host "Send the flat emails to (press Enter for the same address)").Trim()
    if (-not $to) { $to = $user }
    $secure = Read-Host "App password (16 letters; nothing shows while you type)" -AsSecureString
    $pw = [System.Net.NetworkCredential]::new("", $secure).Password.Replace(" ", "")
    Write-Host "Checking with Gmail..."
    $check = Join-Path $env:TEMP "flatbot-mailcheck.py"
    Set-Content -Path $check -Value $py -Encoding ascii
    $result = ($pw | python $check $user $to) | Out-String
    Remove-Item $check -ErrorAction SilentlyContinue
    if ($result -match "^OK") {
        Set-Content -Path $envFile -Encoding utf8 -Value @(
            "# Email settings for the flat bot. Written by local\set-mail.ps1.",
            "SMTP_USER=$user", "SMTP_PASSWORD=$pw", "MAIL_TO=$to")
        Write-Host ""
        Write-Host "Saved. Gmail accepted it and a test email was sent to $to." -ForegroundColor Green
        break
    }
    if ($result -match "^REFUSED") {
        Write-Host "Gmail refused that address and password. The password must be a NEW app password made while signed in as $user." -ForegroundColor Red
    } else {
        Write-Host "Could not reach Gmail: $result" -ForegroundColor Red
    }
    Write-Host "Try again." ; Write-Host ""
}
Read-Host "Press Enter to close"
