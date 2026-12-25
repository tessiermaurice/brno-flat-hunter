"""Send messages to every channel that has its secrets set.

WhatsApp  CALLMEBOT_PHONE + CALLMEBOT_APIKEY   (free bot, see README)
Telegram  TELEGRAM_TOKEN + TELEGRAM_CHAT_ID    (free, most reliable)
Email     SMTP_USER + SMTP_PASSWORD + MAIL_TO  (Gmail app password works)
"""

import os
from datetime import datetime
import smtplib
import urllib.parse
import urllib.request
from email.mime.text import MIMEText

# CallMeBot cuts long messages, so a long digest goes out in several parts.
MAX_CHARS = 1500


def _n(x):
    return f"{int(x):,}".replace(",", " ")


SITE_NAMES = {"bezrealitky": "bezrealitky.cz", "sreality": "sreality.cz", "ulovdomov": "ulovdomov.cz",
              "bazos": "bazos.cz", "idnes": "reality.idnes.cz", "svepomocne": "realitysvepomocne.cz",
              "flatio": "flatio.cz"}
FURNISHED = {"yes": "furnished", "part": "part furnished", "no": "unfurnished"}


def _date(iso):
    try:
        y, m, d = (int(x) for x in iso[:10].split("-"))
        return f"{d}. {m}. {y}"
    except Exception:
        return iso


def fmt_item(it, rank=None):
    """Everything the bot knows about one flat, a few short lines each, for the email."""
    from . import agency
    from .page import flat_code

    head = f"{rank}. " if rank else ""
    kind = "House" if it.get("kind") == "house" else "Flat"
    area = f"{it['area']:.0f} m²" if it.get("area") else "size not given"
    outdoor = "garden" if it.get("garden") else "balcony/loggia/terrace" if it.get("outdoor") else "no balcony"
    facts = [f"{kind} {it.get('layout') or '?'}", area, outdoor]
    if it.get("furnished") in FURNISHED:
        facts.append(FURNISHED[it["furnished"]])
    if it.get("floor") is not None:
        facts.append("ground floor" if it["floor"] == 0 else f"floor {it['floor']}")
    lines = [f"{head}{it['score']}/100 · " + " · ".join(facts)]

    # The monthly price, split the way the advert gives it.
    rent, fees = it["rent"], it.get("fees")
    if it.get("rent_in_text") and fees and it["rent_in_text"] + fees == rent:
        rent = it["rent_in_text"]          # the headline price already held the fees
    extra = it["total"] - rent
    if extra > 0:
        how = "estimated" if it.get("fees_estimated") else "stated in the advert"
        lines.append(f"{_n(it['total'])} Kč/month all in = rent {_n(rent)} + fees and energy {_n(extra)} ({how})")
    else:
        lines.append(f"{_n(it['total'])} Kč/month all in (rent {_n(rent)}, fees included)")

    crowns, how = agency.fee(it)
    if it.get("private"):
        who = "From the owner, no agency fee"
    elif how == "none":
        who = "Agency, but no agency fee"
    elif how in ("site", "text"):
        who = f"Agency, fee {_n(crowns)} Kč once"
    elif how == "estimate":
        who = f"Agency, fee not stated: expect about {_n(crowns)} Kč once (a month's rent + VAT)"
    else:
        who = "Agency or owner not clear"
    lines.append(who)

    where = it.get("district") or "?"
    centre = next((p[0] for p in it.get("score_parts") or [] if p[3] == "centre"), None)
    lines.append(where + (f" · {centre}" if centre else "") + (" (rough map position)" if it.get("approx") else ""))

    sites = [SITE_NAMES.get(it["source"], it["source"])]
    sites += [SITE_NAMES.get(o["source"], o["source"]) for o in it.get("also_on") or [] if o.get("source") != it["source"]]
    when = [f"on {', '.join(dict.fromkeys(sites))}"]
    if it.get("days") is not None:
        when.append(f"{it['days']} days on offer")
    if it.get("available_from") and it["available_from"] > datetime.now().date().isoformat():
        when.append(f"free from {_date(it['available_from'])}")
    lines.append(" · ".join(when).capitalize())

    # Why the score: each part with its points out of the most it could give, biggest first; penalties last.
    parts = it.get("score_parts") or []
    shown = [f"{p[0]} {p[1]}/{p[2]}" for p in sorted((p for p in parts if p[2]), key=lambda p: -p[2])]
    shown += [f"{p[0]} {p[1]}" for p in parts if p[1] < 0]
    if shown:
        lines.append("Points: " + " · ".join(shown))
    if it.get("several_flats"):
        lines.append("Note: the advert offers more than one flat; this is the first one it describes")

    c = it.get("contact") or {}
    reach = [x for x in [c.get("name"), c.get("company"), *(c.get("phones") or []), *(c.get("emails") or [])] if x]
    if reach:
        lines.append("Contact: " + ", ".join(reach))
    lines.append(f"ID {flat_code(it['id'])} · {it['url']}")
    return "\n".join(lines)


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
