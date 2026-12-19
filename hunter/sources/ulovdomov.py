"""ulovdomov.cz: rentals, many directly from owners."""

from ..http import post_json
from ..text import looks_like_agency, parse_fees

API = "https://ud.api.ulovdomov.cz/v1/offer/find?page={page}&perPage=20&sorting=latest"
# Rough box around the city of Brno. The API filters on map bounds.
BRNO = {"northEast": {"lat": 49.2950, "lng": 16.7300}, "southWest": {"lat": 49.1350, "lng": 16.4800}}
PAGES = 20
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
    return out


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
        "available_from": o.get("availableFrom"),
        "description": desc[:600],
        "image": img,
    }
