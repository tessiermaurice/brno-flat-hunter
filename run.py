"""Brno flat hunter.

  python run.py scan     fetch all sites, update data + page, instant alert for great new flats
  python run.py digest   send the morning summary of what arrived since the last one
  python run.py page     rebuild the page from stored data only
"""

import sys
import tomllib
import traceback
from datetime import datetime, timedelta, timezone

from hunter import notify, page, store
from hunter.score import alertable, evaluate, mark_duplicates
from hunter.sources import bazos, bezrealitky, sreality, ulovdomov

SOURCES = {"bezrealitky": bezrealitky, "sreality": sreality, "ulovdomov": ulovdomov, "bazos": bazos}


def load_config():
    with open("config.toml", "rb") as f:
        return tomllib.load(f)


def evaluate_all(cfg, state):
    for it in state["listings"].values():
        it.pop("also_on", None)
        it.pop("dup_of", None)
        it["first_seen"] = it.get("own_first_seen") or it["first_seen"]
        it["own_first_seen"] = it["first_seen"]
        evaluate(it, cfg)
    mark_duplicates(state["listings"].values())


def scan(cfg, state):
    first_run = not state.get("runs")
    known = {lid for lid, it in state["listings"].items() if "detail_error" not in it}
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
    great = [state["listings"][i] for i in new_ids if alertable(state["listings"][i], cfg, cfg["alerts"]["instant_min_score"])]
    if great and not first_run:
        # The very first run sees the whole market as "new"; the digest covers it.
        great.sort(key=lambda r: -r["score"])
        text = "New flat that looks great:\n\n" + "\n\n".join(notify.fmt_item(r) for r in great[:5])
        notify.send("Brno: great new flat", text)
        for r in great:
            r["alerted"] = store.now()
    failed = [k for k, v in report.items() if isinstance(v, str)]
    return failed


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
    notify.send(f"Brno flats: {len(fresh)} new", text)
    state["last_digest"] = store.now()


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else "scan"
    cfg = load_config()
    state = store.load()
    failed = []
    if cmd == "scan":
        failed = scan(cfg, state)
    elif cmd == "digest":
        digest(cfg, state)
    elif cmd == "page":
        evaluate_all(cfg, state)
    else:
        sys.exit(__doc__)
    store.save(state)
    page.build(state)
    if failed and len(failed) == len(SOURCES):
        sys.exit("every source failed")


if __name__ == "__main__":
    main()
