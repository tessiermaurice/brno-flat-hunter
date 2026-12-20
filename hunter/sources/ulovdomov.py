"""ulovdomov.cz: rentals, many directly from owners."""

from datetime import date, timedelta

from ..http import final_url, post_json
from ..text import furnishing, looks_like_agency, parse_fees

API = "https://ud.api.ulovdomov.cz/v1/offer/find?page={page}&perPage=20&sorting=latest"
# Rough box around the city of Brno. The API filters on map bounds.
BRNO = {"northEast": {"lat": 49.2950, "lng": 16.7300}, "southWest": {"lat": 49.1350, "lng": 16.4800}}
PAGES = 20
# The search still hands out adverts that were taken down long ago (one from 2023 was
# still listed in December 2026). An advert older than this is only kept when its own
# page still opens: a dead one redirects to a search page marked "neaktivni".
CHECK_OLDER_THAN_DAYS = 30
LAYOUTS = {
    "twoPlusKk": "2+kk", "twoPlusOne": "2+1", "threePlusKk": "3+kk", "threePlusOne": "3+1",
    "fourPlusKk": "4+kk", "fourPlusOne": "4+1", "fivePlusKk": "5+kk", "fivePlusOne": "5+1",
    "onePlusKk": "1+kk", "onePlusOne": "1+1",
}


def fetch(cfg, known_ids):
    out = []
    for page in range(1, PAGES + 1):
        data = post_json(API.format(page=page), {"offerType": "rent", "propertyType": "flat", "bounds": BRNO})
        offers = (data.get("data") or {}).get("offers") or []
        out += [_normalise(o) for o in offers]
        if page >= (data.get("extraData") or {}).get("totalPages", 0) or not offers:
            break
    return [it for it in out if not _worth_checking(it, cfg) or still_online(it)]


def _worth_checking(item, cfg, today=None):
    """Old adverts only, and only those that could reach the page at all (to spare their server)."""
    limit = ((today or date.today()) - timedelta(days=CHECK_OLDER_THAN_DAYS)).isoformat()
    if not item.get("published") or item["published"] >= limit:
        return False
    return (
        cfg["budget"]["min_rent"] <= item["rent"] <= cfg["budget"]["hard_max"]
        and item.get("layout") in cfg["flat"]["layouts"]
        and (item.get("area") or 0) >= cfg["flat"]["min_area"]
    )


def still_online(item, where=final_url):
    try:
        end = where(item["url"])
    except Exception:
        return True   # the site not answering says nothing about this advert
    return "neaktivni" not in end and "/" + item["id"].split(":")[1] in end


def _normalise(o):
    conv = set(o.get("convenience") or [])
    note = o.get("priceNote") or ""
    desc = o.get("description") or ""
    fees = (o.get("monthlyFeesPrice") or {}).get("value") if isinstance(o.get("monthlyFeesPrice"), dict) else o.get("monthlyFeesPrice")
    known = fees is not None
    if not known:
        fees, known = parse_fees(note)
    if not known:
        fees, known = parse_fees(desc)
    photos = o.get("photos") or []
    img = photos[0].get("path") if photos and isinstance(photos[0], dict) else None
    gps = o.get("geoCoordinates") or {}
    return {
        "id": f"ulovdomov:{o['id']}",
        "source": "ulovdomov",
        "url": o.get("absoluteUrl"),
        "title": o.get("title"),
        "rent": int((o.get("rentalPrice") or {}).get("value") or 0),
        "fees": fees,
        "fees_known": known,
        "fees_note": note or None,
        "area": o.get("area"),
        "layout": LAYOUTS.get(o.get("disposition")),
        "district": ", ".join(
            x for x in [(o.get("villagePart") or {}).get("title"), (o.get("street") or {}).get("title")] if x
        ),
        "city": (o.get("village") or {}).get("title"),
        "lat": gps.get("lat"),
        "lon": gps.get("lng"),
        "private": bool(o.get("isNoCommission")) or not looks_like_agency(desc),
        "outdoor": bool(conv & {"balcony", "loggia", "terrace"}),
        "garden": "garden" in conv,
        "furnished": furnishing(f"{o.get('title') or ''} {desc}"),
        "available_from": o.get("availableFrom"),
        "published": (o.get("published") or "")[:10] or None,
        "description": desc[:600],
        "image": img,
    }
