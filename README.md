# Brno flat hunter

Checks bezrealitky.cz, sreality.cz, ulovdomov.cz, reality.bazos.cz, reality.idnes.cz, flatio.cz
and svepomocne.cz every hour for flats (and houses) to rent in Brno, scores each one against `config.toml`, and:

- emails a **daily summary** (at 07:00 Prague) of the best new ones,
- sends an **instant message** when an exceptional flat appears (good ones go in hours),
- keeps a **search page** (`docs/index.html`): every flat as a pin on a map next to the ranked list,
  with filters (price range, size range, layout, furniture, agency, balcony, days on offer), a shortlist,
  "contacted" marks and notes. Each flat shows where it won points (+) and where it lost them (−).

It runs on your laptop (Windows Task Scheduler). GitHub only keeps the repo and its saved data.

## How the score works (0 to 100)

| Part | Points |
|---|---|
| Size (matters most) | 5 at 50 m², up to 35 at 100 m²+ |
| Total price (rent + fees + energy) | 32 up to 17 000, sliding to 20 at 25 000; one crown over 25 000 it drops to 6, and to 0 at 28 000 |
| Layout | 2+1: 15, 3+1: 13, 3+kk: 12, 4+: 11, 2+kk: 10 |
| Location | Zábrdovice / Veveří / Stránice / Žabovřesky: 20, other central parts: 12, otherwise by distance |
| Outdoor | balcony/loggia/terrace: 8, garden: 14 |
| No agency | 8 |
| Unfurnished | 6, partly furnished: 3, furnished or not stated: 0 |
| Close to the centre | 6 on náměstí Svobody, falling to 0 at 4 km |
| Fresh advert | 8 up to 3 days on offer, falling to 0 at 30 days |

The points are added up and shown as a share of the most a flat could get, so the score is 0 to 100.

**Days on offer** count from the day the site says the advert was published. All four sites give
that date (bazos moves it when the owner renews the advert; for bezrealitky the hunter opens each new
advert once to read it). If a date is ever missing, the count starts on the day the hunter first saw
the advert and the page says "first seen ... or more". A flat posted on several sites counts from its
earliest advert.

**Furniture** comes from the site's own field on sreality and bezrealitky, and from the wording of
the advert on ulovdomov and bazos ("not stated" when the text does not say).

**Dead adverts**: ulovdomov's search keeps handing out adverts that were taken down long ago. One
older than 30 days is only kept when its own page still opens.

Out completely: total over 28 000, under 50 m², 1+kk/1+1, outside Brno.
Between 25 000 and 28 000 a flat is only messaged if it scores 75+.
Agencies are kept on the page (scored lower, tick "Include agencies") but never messaged.
The same flat on several sites is shown once: same layout, same rent, about the same size and the
same place (within 750 m on the map, or the street named in the text for bazos, which has no map position).
bazos flats have no pin on the map; they are in the list, marked "not on the map".
When a listing does not say what the fees are, they are estimated at 1 500 + 40 Kč per m²
and marked "fees estimated".

**Your own places**: `[page] marks` in `config.toml` puts a red dot on the map (a workplace, a school).

**Colours**: pins and scores run from green (best) through pale blue to white (lowest).

Change any of this in `config.toml`.

## Setup (about 10 minutes)

1. **Message channels**: put each setting below as a `NAME=value` line in
   `C:\brno-flat-hunter-local\mail.env` (see "Run it on your laptop"). For a run started on GitHub,
   the same names go in repo Settings → Secrets and variables → Actions.
   Set up at least one channel; every channel that has its settings filled in gets the messages.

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

3. **Start**: run `local\install.ps1` (below). The first scan reads every new listing once; later
   scans only read new ones. `python run.py digest` tests your messages.

**When things arrive**: the laptop scans every hour from 07:00 to 23:00 while it is on. The daily
summary is not tied to one run: the first scan at or after 07:00 Prague time sends it, once a day
(`digest_hour` in `config.toml`). A sleeping laptop wakes itself for each run (wake timers on), waits
for Wi-Fi, and goes back to sleep afterwards; one that was switched off sends it when it is back. If a
message cannot be sent, the scan is still saved and the summary or alert is tried again next run.

GitHub no longer scans on a timer (its scheduled runs were skipped for hours, and idnes refused it).
The workflow can still be started by hand: Actions → hunt → Run workflow.

Shortlist marks and notes on the page are saved in your browser (localStorage), so use the
same browser/phone to follow up.

## Run it on your laptop (Windows)

1. Install once (from this folder):
   `powershell -ExecutionPolicy Bypass -File local\install.ps1`
   It makes `C:\brno-flat-hunter-local\` with the bot's own copy of the repo (`repo\`), so the bot never
   touches your working copy, and a scheduled task "Brno flat bot" that runs `local\run.ps1` every hour.
2. Email: make a Gmail app password (https://myaccount.google.com/apppasswords), then run
   `powershell -ExecutionPolicy Bypass -File local\set-mail.ps1`. It asks for the address and the
   password, checks them with Gmail, sends a test email and only then saves them in
   `C:\brno-flat-hunter-local\mail.env`. That file stays on the laptop, never in the repo.
3. Each run pulls the latest code and `config.toml` from GitHub, scans, emails, and pushes the new
   listings and page back. `C:\brno-flat-hunter-local\bot.log` has one line per run.

Change your search in `config.toml` and push it; the next run picks it up.

By hand:

```bash
python run.py scan     # fetch + score + rebuild the page (+ the day's summary if it is due)
python run.py digest   # send the summary now (prints it if no channel is set)
python run.py page     # rescore and rebuild the page from stored data
python -m unittest discover -s tests
```

Python 3.11+, no packages to install.

## When something breaks

Sites change their pages. Each run records per site how many listings it read, or why it
failed, in `data/listings.json` → `runs`, and the daily summary says which site could not be
read. A failing site never marks its flats as gone. The fix is usually in one file under
`hunter/sources/`.
