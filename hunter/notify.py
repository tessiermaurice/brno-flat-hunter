"""Send messages to every channel that has its secrets set.

WhatsApp  CALLMEBOT_PHONE + CALLMEBOT_APIKEY   (free bot, see README)
Telegram  TELEGRAM_TOKEN + TELEGRAM_CHAT_ID    (free, most reliable)
Email     SMTP_USER + SMTP_PASSWORD + MAIL_TO  (Gmail app password works)
"""

import os
import smtplib
import urllib.parse
import urllib.request
from email.mime.text import MIMEText

# CallMeBot cuts long messages, so a long digest goes out in several parts.
MAX_CHARS = 1500


def _n(x):
    return f"{int(x):,}".replace(",", " ")


def fmt_item(it, rank=None):
    outdoor = " · garden" if it.get("garden") else (" · balcony" if it.get("outdoor") else "")
    est = "" if not it.get("fees_estimated") else " (energy estimated)" if it.get("fees_known") else " (fees estimated)"
    head = f"{rank}. " if rank else ""
    area = f"{it['area']:.0f}" if it.get("area") else "?"
    return (
        f"{head}*{it['score']}/100* {it.get('layout')}, {area} m²{outdoor}\n"
        f"{_n(it['total'])} Kč/month all in{est}, rent {_n(it['rent'])}\n"
        f"{it.get('district') or '?'} ({it['source']}"
        + (f", {it['days']} days on offer" if it.get("days") is not None else "") + ")\n"
        f"{it['url']}"
    )


def _chunks(text):
    out, cur = [], ""
    for block in text.split("\n\n"):
        if cur and len(cur) + len(block) + 2 > MAX_CHARS:
            out.append(cur)
            cur = block
        else:
            cur = f"{cur}\n\n{block}" if cur else block
    return out + [cur]


def _get(url):
    with urllib.request.urlopen(url, timeout=30) as r:
        return r.status, r.read().decode(errors="replace")


def _whatsapp(text, phone, key):
    for chunk in _chunks(text):
        q = urllib.parse.urlencode({"phone": phone, "text": chunk, "apikey": key})
        status, body = _get("https://api.callmebot.com/whatsapp.php?" + q)
        if status != 200 or "error" in body.lower()[:300]:
            raise RuntimeError(f"CallMeBot refused the message: {body[:300]}")


def _telegram(text, token, chat_id):
    for chunk in _chunks(text):
        data = urllib.parse.urlencode(
            {"chat_id": chat_id, "text": chunk.replace("*", ""), "disable_web_page_preview": "true"}
        ).encode()
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
        with urllib.request.urlopen(req, timeout=30) as r:
            if r.status != 200:
                raise RuntimeError(f"Telegram refused the message: {r.status}")


def _email(subject, text, user, password, to):
    msg = MIMEText(text.replace("*", ""), "plain", "utf-8")
    msg["Subject"], msg["From"], msg["To"] = subject, user, to
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    with smtplib.SMTP_SSL(host, int(os.environ.get("SMTP_PORT", "465")), timeout=30) as s:
        try:
            s.login(user, password)
        except (smtplib.SMTPAuthenticationError, smtplib.SMTPServerDisconnected):
            # Gmail answers a wrong app password with 535 and then often just hangs up.
            raise RuntimeError(f"Gmail refused the login for {user} (wrong address or app password?) "
                               "or the connection dropped") from None
        s.send_message(msg)


def send(subject, text):
    """Returns the channels that got it. Raises only if every channel failed."""
    env = os.environ.get
    channels = []
    if env("CALLMEBOT_PHONE") and env("CALLMEBOT_APIKEY"):
        channels.append(("whatsapp", lambda: _whatsapp(text, env("CALLMEBOT_PHONE"), env("CALLMEBOT_APIKEY"))))
    if env("TELEGRAM_TOKEN") and env("TELEGRAM_CHAT_ID"):
        channels.append(("telegram", lambda: _telegram(text, env("TELEGRAM_TOKEN"), env("TELEGRAM_CHAT_ID"))))
    if env("SMTP_USER") and env("SMTP_PASSWORD") and env("MAIL_TO"):
        channels.append(("email", lambda: _email(subject, text, env("SMTP_USER"), env("SMTP_PASSWORD"), env("MAIL_TO"))))
    if not channels:
        print(f"--- no channel configured; would send: {subject} ---\n{text}\n---")
        return []
    sent, errors = [], []
    for name, fn in channels:
        try:
            fn()
            sent.append(name)
        except Exception as e:
            errors.append(f"{name}: {e}")
            print(f"!! {name} failed: {e}")
    if not sent:
        raise RuntimeError("every channel failed: " + "; ".join(errors))
    return sent
