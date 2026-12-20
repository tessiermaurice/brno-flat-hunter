import json
import os
import tempfile
from datetime import datetime, timedelta, timezone

PATH = os.path.join(os.path.dirname(__file__), "..", "data", "listings.json")
# A listing missing from this many runs in a row is treated as taken.
GONE_AFTER_MISSES = 3


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def prague(dt):
    """A UTC time as Prague wall-clock time. Done by hand because Windows has no time zone database."""
    def last_sunday(month):
        d = datetime(dt.year, month, 31, 1, tzinfo=timezone.utc)
        return d - timedelta(days=(d.weekday() + 1) % 7)
    summer = last_sunday(3) <= dt < last_sunday(10)
    return dt.astimezone(timezone(timedelta(hours=2 if summer else 1)))


def load(path=PATH):
    if not os.path.exists(path):
        return {"listings": {}, "last_digest": None, "runs": []}
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save(state, path=PATH):
    # Write to a temp file and rename, so a killed run never leaves half a file.
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), suffix=".tmp")
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, path)


def merge(state, fetched, ok_sources):
    """Add this run's listings to everything seen before. Returns the new ids.

    Listings from a source that failed this run are left alone rather than
    counted as missing, so one site being down does not mark its flats taken.
    """
    ts = now()
    db = state["listings"]
    new_ids = []
    seen = set()
    for item in fetched:
        lid = item["id"]
        seen.add(lid)
        old = db.get(lid)
        if item.pop("dead", False):
            # Its own page is gone although the site's search still lists it.
            if old is None:
                # Remembered, never shown and never announced, so it is not opened again on every scan.
                item.update(first_seen=ts, last_seen=ts, misses=0, active=False, dead=True, price_history=[[ts, item["rent"]]])
                db[lid] = item
            else:
                old.update(active=False, dead=True, last_seen=ts)
            continue
        checked = item.pop("checked", False)
        if old is not None and old.get("dead"):
            if not checked:
                old["last_seen"] = ts
                continue          # still in the search, not opened this time: it stays dead
            old.pop("dead")       # opened and alive again
        if old is None:
            item.update(first_seen=ts, last_seen=ts, misses=0, active=True, price_history=[[ts, item["rent"]]])
            db[lid] = item
            new_ids.append(lid)
            continue
        refetched = bool(item.get("detail_keys"))
        kept = {} if refetched else {k: old[k] for k in old.get("detail_keys", []) if k in old}
        history = old.get("price_history", [])
        if history and history[-1][1] != item["rent"]:
            history.append([ts, item["rent"]])
        merged = {**old, **item, **kept}
        if refetched and "detail_error" not in item:
            merged.pop("detail_error", None)   # a good read clears an earlier failure
        merged.update(last_seen=ts, misses=0, active=True, price_history=history,
                      detail_keys=item["detail_keys"] if refetched else old.get("detail_keys", []))
        db[lid] = merged
    for lid, old in db.items():
        if lid in seen or old["source"] not in ok_sources:
            continue
        old["misses"] = old.get("misses", 0) + 1
        if old["misses"] >= GONE_AFTER_MISSES:
            old["active"] = False
    return new_ids
