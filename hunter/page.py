import hashlib
import json
import os
from datetime import datetime

from . import agency
from .store import prague

OUT = os.path.join(os.path.dirname(__file__), "..", "docs", "index.html")
TEMPLATE = os.path.join(os.path.dirname(__file__), "page.html")   # the page itself: layout, styles and script

# Each site's name as the page shows it, and the letter its flats' IDs start with.
SITES = {
    "bezrealitky": ("bezrealitky.cz", "B"),
    "sreality": ("sreality.cz", "S"),
    "ulovdomov": ("ulovdomov.cz", "U"),
    "bazos": ("bazos.cz", "Z"),
    "idnes": ("reality.idnes.cz", "I"),
    "svepomocne": ("realitysvepomocne.cz", "R"),
    "flatio": ("flatio.cz", "F"),
}

# What the page needs to know about a flat. The advert's own text stays on the advert's site: the page carries
# only the short price note and the sentence the fees were read from, so you can check the reading.
KEEP = ["id", "source", "url", "title", "kind", "rent", "total", "area", "layout", "district",
        "fees", "fees_known", "fees_estimated", "fees_guess", "fees_people", "fees_note", "fees_quote",
        "energy_extra", "energy_unsure", "energy_in", "rent_in_text",
        "private", "outdoor", "garden", "image", "score", "score_parts", "first_seen", "last_seen",
        "active", "available_from", "price_history", "floor", "also_on", "lat", "lon", "listed", "listed_known", "furnished", "contact", "approx"]


def _labels(state):
    """Where each neighbourhood sits, worked out from the adverts themselves.

    Only drawn when the page has no street map behind the pins.
    """
    spots = {}
    for it in state["listings"].values():
        if it["source"] == "ulovdomov" and it.get("lat") and it.get("lon") and it.get("district"):
            spots.setdefault(it["district"].split(",")[0].strip(), []).append((it["lat"], it["lon"]))
    return [
        {"name": name, "lat": sum(p[0] for p in pts) / len(pts), "lon": sum(p[1] for p in pts) / len(pts)}
        for name, pts in spots.items() if len(pts) >= 3
    ]


def flat_code(listing_id, taken=None):
    """A short name for one flat, to quote to someone else: site letter and four characters, "S-7K2Q".

    Worked out from the advert's own number, so it is the same on every copy of the page.
    """
    source, _, number = listing_id.partition(":")
    letter = SITES.get(source, ("", "X"))[1]
    digest = hashlib.sha1(listing_id.encode()).digest()
    n = int.from_bytes(digest[:8], "big")
    alphabet = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"   # no 0/O or 1/I to mix up when read aloud
    chars = ""
    for _ in range(8):
        chars += alphabet[n % 32]
        n //= 32
    for length in range(4, 9):   # a longer one only if two flats would share the short one
        code = f"{letter}-{chars[:length]}"
        if taken is None or code not in taken:
            break
    if taken is not None:
        taken.add(code)
    return code


def build(state, out=OUT, tiles=True, photos=True, cfg=None, basemap=None, marks=None):
    """Write the page. tiles/photos off is for hosts that block pictures from other sites.

    basemap: packed OpenStreetMap streets to draw in place of the tiles (see README).
    """
    rows = [{k: it.get(k) for k in KEEP} for it in state["listings"].values() if not it.get("reject") and not it.get("dead")]
    for r in rows:   # what the agency takes once, in crowns: said by the site, by the advert, or the usual month's rent + VAT
        item = state["listings"][r["id"]]
        r["agency_fee"], r["agency_how"] = agency.fee(item)
        r["agency_quote"] = item.get("agency_fee_quote") if r["agency_how"] in ("text", "none", "estimate") else None
    rows.sort(key=lambda r: (-r["active"], -r["score"]))
    taken = set()
    for r in sorted(rows, key=lambda r: r["first_seen"] or ""):
        r["code"] = flat_code(r["id"], taken)
    updated = "never"
    if state.get("runs"):
        updated = prague(datetime.fromisoformat(state["runs"][-1]["at"])).strftime("%d.%m. %H:%M")
    cfg = cfg or {}
    loc = cfg.get("location", {})
    opts = {
        "tiles": tiles, "photos": photos, "updated": updated,
        "sites": {name: shown for name, (shown, _) in SITES.items()},
        # How the page explains an estimate: the same numbers the scoring used.
        "est": cfg.get("fee_estimate", {}), "people": cfg.get("household", {}).get("people", 2),
        "center": loc.get("center", [49.1951, 16.6078]),
        "rings": [km for km, _ in loc.get("distance_points", [])],
        "labels": [] if tiles or basemap else _labels(state),
        "base": None if tiles else basemap,
        # Places of your own to show as a red dot: [{"name": ..., "lat": ..., "lon": ...}]
        "marks": marks if marks is not None else cfg.get("page", {}).get("marks", []),
    }
    # The data sits inside a <script>, so no "<" may reach the page as written: an advert's text could close the script.
    dump = lambda x: json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")  # noqa: E731
    with open(TEMPLATE, encoding="utf-8") as f:
        top, rest = f.read().split("__DATA__", 1)
    middle, bottom = rest.split("__OPTS__", 1)
    html = top + dump(rows) + middle + dump(opts) + bottom
    os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    return out
