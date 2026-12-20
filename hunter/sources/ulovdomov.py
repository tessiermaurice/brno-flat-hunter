"""ulovdomov.cz: rentals, many directly from owners."""

import re
from datetime import date, datetime, timedelta, timezone

from ..http import final_url, post_json
from .. import agency, fees
from ..text import rented_by_room, contact, furnishing, looks_like_agency, parse_layout

API = "https://ud.api.ulovdomov.cz/v1/offer/find?page={page}&perPage=20&sorting=latest"
# Rough box around the city of Brno. The API filters on map bounds.
BRNO = {"northEast": {"lat": 49.2950, "lng": 16.7300}, "southWest": {"lat": 49.1350, "lng": 16.4800}}
PAGES = 20
# The search still hands out adverts that were taken down long ago (one from 2023 was
# still listed in December 2026). An advert older than this is only kept when its own
# page still opens: a dead one redirects to a search page marked "neaktivni".
CHECK_OLDER_THAN_DAYS = 14
LAYOUTS = {
    "twoPlusKk": "2+kk", "twoPlusOne": "2+1", "threePlusKk": "3+kk", "threePlusOne": "3+1",
    "fourPlusKk": "4+kk", "fourPlusOne": "4+1", "fivePlusKk": "5+kk", "fivePlusOne": "5+1",
    "onePlusKk": "1+kk", "onePlusOne": "1+1",
}


def fetch(cfg, known_ids):
    out = []
    for kind in ("flat", "house"):
        for page in range(1, PAGES + 1):
            data = post_json(API.format(page=page), {"offerType": "rent", "propertyType": kind, "bounds": BRNO})
            offers = (data.get("data") or {}).get("offers") or []
            out += [dict(_normalise(o), kind=kind) for o in offers]
            if page >= (data.get("extraData") or {}).get("totalPages", 0) or not offers:
                break
    slot = _slot()
    for it in out:
        # Opening every old advert on every scan would be thousands of requests a day. An advert is
        # checked when the bot first meets it, then once a day, in "its" scan of the day.
        if _worth_checking(it, cfg) and (it["id"] not in known_ids or int(it["id"].split(":")[1]) % SLOTS == slot):
            it["dead" if not still_online(it) else "checked"] = True   # the store remembers a dead advert
    return out


SLOTS = 36   # scans a day (two an hour, 04:00 to 22:00 UTC)


def _slot(now=None):
    now = now or datetime.now(timezone.utc)
    return (now.hour * 2 + now.minute // 30) % SLOTS


def _worth_checking(item, cfg, today=None):
    """Old or undated adverts only, and only those that could reach the page at all (to spare their server)."""
    limit = ((today or date.today()) - timedelta(days=CHECK_OLDER_THAN_DAYS)).isoformat()
    if item.get("published") and item["published"] >= limit:   # an advert with no date is checked too
        return False
    return (
        cfg["budget"]["min_rent"] <= item["rent"] <= cfg["budget"]["hard_max"]
        and ("other_layout_points" in cfg["flat"] or item.get("layout") in cfg["flat"]["layouts"])
        and (item.get("area") or 0) >= cfg["flat"]["min_area"]
    )


def still_online(item, where=final_url):
    try:
        end = where(item["url"])
    except Exception:
        return True   # the site not answering says nothing about this advert
    return "neaktivni" not in end and re.search(r"/" + item["id"].split(":")[1] + r"(?!\d)", end) is not None


def _normalise(o):
    conv = set(o.get("convenience") or [])
    note = o.get("priceNote") or ""
    desc = o.get("description") or ""
    # The site adds its own price fields under the advert's text ("Poznámka k ceně: + 4 000 Kč ..., Měsíční poplatky:
    # 0 Kč, Provize: Ano"). The note is read on its own, so the copy is cut off: read twice, one payment became two.
    # Only that closing block is cut: the note line and the site's own rows after it, to the end of the text.
    tail = re.search(r"\r?\n(?:[ \t]*(?:-[ \t]*){3,}\r?\n\s*)?Poznámka k ceně:[^\n]*(?:\r?\n(?:Měsíční poplatky|Provize|Kauce|Vratná kauce)[^\n]*)*\s*$", desc)
    said_fee = desc[tail.start():] if tail else ""
    desc = desc[:tail.start()].rstrip() if tail else desc
    stated = (o.get("monthlyFeesPrice") or {}).get("value") if isinstance(o.get("monthlyFeesPrice"), dict) else o.get("monthlyFeesPrice")
    rent = int((o.get("rentalPrice") or {}).get("value") or 0)
    # The site's own "monthly fees" field when it is filled in; the price note and the text say what
    # still comes on top of it ("+ plyn a elektřina přepis na nájemce").
    money = fees.read(notes=[note], text=desc, rent=rent or None, stated=stated or None)
    photos = o.get("photos") or []
    img = photos[0].get("path") if photos and isinstance(photos[0], dict) else None
    gps = o.get("geoCoordinates") or {}
    return {
        "id": f"ulovdomov:{o['id']}",
        "source": "ulovdomov",
        "url": o.get("absoluteUrl"),
        "title": o.get("title"),
        "rent": rent,
        **money,
        "fees_note": note or None,
        "area": o.get("area"),
        "layout": LAYOUTS.get(o.get("disposition")) or parse_layout(o.get("title")),
        "district": ", ".join(
            x for x in [(o.get("villagePart") or {}).get("title"), (o.get("street") or {}).get("title")] if x
        ),
        "city": (o.get("village") or {}).get("title"),
        "lat": gps.get("lat"),
        "lon": gps.get("lng"),
        # The site's closing rows ("Provize: Ano", "+ provize RK") say whether an agency lets it: read them here too.
        "private": bool(o.get("isNoCommission")) or not looks_like_agency(f"{note}\n{desc}\n{said_fee}"),
        **agency.read(f"{note}\n{desc}\n{said_fee}", none=bool(o.get("isNoCommission"))),
        "outdoor": bool(conv & {"balcony", "loggia", "terrace"}),
        "garden": "garden" in conv,
        "furnished": furnishing(f"{o.get('title') or ''} {desc}"),
        "available_from": o.get("availableFrom"),
        "published": (o.get("published") or "")[:10] or None,
        "description": desc[:600],
        "roommate": rented_by_room(desc) or None,
        "contact": contact(text=desc),   # the site keeps phone numbers behind its sign-in
        "image": img,
    }
