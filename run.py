"""Brno flat hunter.

  python run.py scan     fetch all sites, update data + page, instant alert for great new flats,
                         and send the morning summary if today's has not gone out yet
  python run.py digest   send the summary right now (to test your messages)
  python run.py page     rebuild the page from stored data only
"""

import sys
import tomllib
import traceback
from datetime import datetime, timedelta, timezone

from hunter import fees, notify, page, store
from hunter.score import alertable, evaluate, mark_duplicates
from hunter.sources import bazos, bezrealitky, flatio, idnes, sreality, svepomocne, ulovdomov

SOURCES = {"bezrealitky": bezrealitky, "sreality": sreality, "ulovdomov": ulovdomov, "bazos": bazos, "idnes": idnes,
           "svepomocne": svepomocne, "flatio": flatio}


def load_config():
    with open("config.toml", "rb") as f:
        cfg = tomllib.load(f)
    fees.PEOPLE = int(cfg.get("household", {}).get("people", 2))   # fees charged by the person are worked out for this many
    return cfg


def evaluate_all(cfg, state):
    for it in state["listings"].values():
        it.pop("also_on", None)
        it.pop("dup_of", None)
        it.pop("earliest_copy", None)
        it["first_seen"] = it.get("own_first_seen") or it["first_seen"]
        it["own_first_seen"] = it["first_seen"]
        evaluate(it, cfg)
    mark_duplicates(state["listings"].values())
    for it in state["listings"].values():
        if it.get("also_on"):
            evaluate(it, cfg)   # its age is now that of the earliest copy


def scan(cfg, state):
    first_run = not state.get("runs")
    # "Known" listings keep their stored details. One whose details failed, or were read by
    # an older version of its site's parser, is read again.
    known = {
        lid for lid, it in state["listings"].items()
        if "detail_error" not in it and it.get("parser", 1) == getattr(SOURCES.get(it["source"]), "PARSER", 1)
    }
    fetched, ok, report = [], set(), {}
    for name, mod in SOURCES.items():
        try:
            items = mod.fetch(cfg, known)
        except Exception as e:
            # A failure is recorded and shown, never silently treated as "no flats".
            report[name] = f"FAILED: {e}"
            traceback.print_exc()
            continue
        if not items:
            report[name] = "FAILED: 0 listings (site changed?)"
            continue
        ok.add(name)
        fetched += items
        report[name] = len(items)
    new_ids = store.merge(state, fetched, ok)
    evaluate_all(cfg, state)
    state["runs"] = (state.get("runs") or [])[-200:] + [{"at": store.now(), "sources": report, "new": len(new_ids)}]
    print("sources:", report, "| new:", len(new_ids))

    # A flat already known from another site is not news.
    new_ids = [i for i in new_ids if state["listings"][i]["first_seen"] == state["listings"][i]["own_first_seen"]]
    # Plus any whose message could not be sent last time.
    waiting = [lid for lid, it in state["listings"].items() if it.get("alert_pending") and it.get("active")]
    great = [state["listings"][i] for i in dict.fromkeys(new_ids + waiting)
             if alertable(state["listings"][i], cfg, cfg["alerts"]["instant_min_score"])]
    problems = []
    if great and not first_run:
        # The very first run sees the whole market as "new"; the digest covers it.
        great.sort(key=lambda r: -r["score"])
        text = "New flat that looks great:\n\n" + "\n\n".join(notify.fmt_item(r) for r in great[:5])
        try:
            notify.send("Brno: great new flat", text)
        except Exception as e:
            # Keep what was scanned and try the message again next run.
            problems.append(f"instant message not sent: {e}")
            for r in great:
                r["alert_pending"] = True
        else:
            for r in great:
                r.pop("alert_pending", None)
                r["alerted"] = store.now()
    failed = [k for k, v in report.items() if isinstance(v, str)]
    return failed, problems


def digest_due(cfg, state, at=None):
    """True once a day, from digest_hour Prague time on.

    GitHub starts scheduled runs late, sometimes by hours, so the summary is not tied
    to one run: the first scan after the hour sends it.
    """
    local = store.prague(at or datetime.now(timezone.utc))
    if local.hour < cfg["alerts"].get("digest_hour", 7):
        return False
    last = state.get("last_digest")
    return not last or store.prague(datetime.fromisoformat(last)).date() < local.date()


def digest(cfg, state):
    since = state.get("last_digest") or (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    fresh = [
        it for it in state["listings"].values()
        if it["first_seen"] > since and it.get("active") and alertable(it, cfg, cfg["alerts"]["digest_min_score"])
    ]
    fresh.sort(key=lambda r: -r["score"])
    top = fresh[: cfg["alerts"]["digest_max_items"]]
    last_run = (state.get("runs") or [{}])[-1]
    broken = [k for k, v in last_run.get("sources", {}).items() if isinstance(v, str)]
    warn = f"\n\n(could not read: {', '.join(broken)})" if broken else ""
    if top:
        more = f"\n\n+{len(fresh) - len(top)} more on the page" if len(fresh) > len(top) else ""
        text = f"Good morning! {len(fresh)} new flats worth a look:\n\n" + "\n\n".join(
            notify.fmt_item(r, i + 1) for i, r in enumerate(top)
        ) + more + warn
    else:
        text = "Good morning! No new flats matching your search since yesterday." + warn
    if notify.send(f"Brno flats: {len(fresh)} new", text):
        state["last_digest"] = store.now()
    # With no channel set up nothing was delivered, so those flats stay "new"
    # for the first summary that really reaches you.


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scan"
    cfg = load_config()
    state = store.load()
    failed, problems = [], []
    if cmd == "scan":
        failed, problems = scan(cfg, state)
    elif cmd == "page":
        evaluate_all(cfg, state)
    elif cmd != "digest":
        sys.exit(__doc__)
    if cmd == "digest" or (cmd == "scan" and digest_due(cfg, state)):
        try:
            digest(cfg, state)
        except Exception as e:
            problems.append(f"summary not sent: {e}")
    # Save before reporting trouble: a message that failed must not throw the scan away.
    store.save(state)
    page.build(state, cfg=cfg)
    if failed and len(failed) == len(SOURCES):
        problems.append("every source failed")
    if problems:
        sys.exit("; ".join(problems))


if __name__ == "__main__":
    main()
