# Brno flat hunter

Checks bezrealitky.cz, sreality.cz, ulovdomov.cz and reality.bazos.cz every 30 minutes for
flats to rent in Brno, scores each one against `config.toml`, and:

- sends a **morning digest** (07:00 Prague) of the best new ones,
- sends an **instant message** when an exceptional flat appears (good ones go in hours),
- keeps a **ranking page** (`docs/index.html`) where you shortlist, mark "contacted" and keep notes.

It runs for free on GitHub Actions. Nothing has to stay on at home.

## How the score works (0 to 100)

| Part | Points |
|---|---|
| Size (matters most) | 5 at 50 m², up to 35 at 100 m²+ |
| Total price (rent + fees + energy) | 16 to 20 anywhere in budget (cheaper only nudges it); 14 down to 4 between 25 000 and 28 000 |
| Layout | 2+1: 15, 3+1: 13, 3+kk: 12, 4+: 11, 2+kk: 10 |
| Location | Zábrdovice / Veveří / Stránice / Žabovřesky: 20, other central parts: 12, otherwise by distance |
| Outdoor | balcony/loggia/terrace: 8, garden: 14 |
| No agency | 8 |

Out completely: total over 28 000, under 50 m², 1+kk/1+1, outside Brno.
Between 25 000 and 28 000 a flat is only messaged if it scores 75+.
Agencies are kept on the page (scored lower, toggle "show agencies") but never messaged.
When a listing does not say what the fees are, they are estimated at 1 500 + 40 Kč per m²
and marked "fees estimated". Hover a score on the page to see where the points came from.

Change any of this in `config.toml`.

## Setup (about 10 minutes)

1. **Secrets**: repo Settings → Secrets and variables → Actions → New repository secret.
   Set up at least one channel; every channel that has its secrets set gets the messages.

   **WhatsApp (CallMeBot, free)**
   - Open https://www.callmebot.com/blog/free-api-whatsapp-messages/ and add the bot's number
     to your contacts. (When last checked the bot said it was full and to try again in a few days.)
   - Send it on WhatsApp: `I allow callmebot to send me messages`. It replies with an API key.
   - Secrets: `CALLMEBOT_PHONE` = your number like `+420123456789`, `CALLMEBOT_APIKEY` = the key.

   **Telegram (free, the most reliable)**
   - In Telegram, message `@BotFather`, send `/newbot`, follow the steps, copy the token.
   - Send any message to your new bot, then open
     `https://api.telegram.org/bot<TOKEN>/getUpdates` and copy `"chat":{"id": ...}`.
   - Secrets: `TELEGRAM_TOKEN`, `TELEGRAM_CHAT_ID`.

   **Email (Gmail)**
   - Create an app password: https://myaccount.google.com/apppasswords
   - Secrets: `SMTP_USER` (your Gmail), `SMTP_PASSWORD` (the app password), `MAIL_TO`.

2. **Page**: Settings → Pages → Deploy from a branch → `main` / `/docs`.
   Free on a public repo; a private repo needs GitHub Pro for Pages. Your phone number and keys
   are secrets and never end up in the repo, only public listing data and your search settings.
   (Or just open `docs/index.html` from the repo.)

3. **Start**: Actions → hunt → Run workflow (`scan`). The first scan takes about 15 minutes because
   it reads every listing once; later scans only read new ones. Run `digest` to test your messages.

**GitHub minutes**: unlimited on a public repo. A private repo gets 2 000 free minutes a month,
which every-30-minutes scanning uses up; there, change `*/30` to `0` in
`.github/workflows/hunt.yml` to scan hourly.

Shortlist marks and notes on the page are saved in your browser (localStorage), so use the
same browser/phone to follow up.

## Run it on your own computer

```bash
python run.py scan     # fetch + score + rebuild the page
python run.py digest   # send the summary (prints it if no channel is set)
python -m unittest discover -s tests
```

Python 3.11+, no packages to install.

## When something breaks

Sites change their pages. Each run records per site how many listings it read, or why it
failed, in `data/listings.json` → `runs`, and the morning message says which site could not be
read. A failing site never marks its flats as gone. The fix is usually in one file under
`hunter/sources/`.
