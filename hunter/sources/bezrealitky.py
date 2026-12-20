"""bezrealitky.cz: owners only, no agencies by design.

Their GraphQL API refuses outside clients, so this reads the data the listing
page embeds for its own first render (__NEXT_DATA__ apolloCache).
"""

import json
import re
from datetime import datetime, timezone

from ..http import get_text
from .. import fees
from ..text import rented_by_room, contact, furnishing, outdoor_flags

LIST = (
    "https://www.bezrealitky.cz/vypis/nabidka-pronajem/byt/brno"
    "?priceTo={price_to}&surfaceFrom={area}&page={page}"
)
PAGES = 25
# Raise this when _details reads something new: stored adverts are then read again once.
PARSER = 5
NEXT_DATA = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)
LAYOUTS = {
    "DISP_2_KK": "2+kk", "DISP_2_1": "2+1", "DISP_3_KK": "3+kk", "DISP_3_1": "3+1",
    "DISP_4_KK": "4+kk", "DISP_4_1": "4+1", "DISP_5_KK": "5+kk", "DISP_5_1": "5+1",
    "DISP_6_KK": "6+kk", "DISP_6_1": "6+1", "DISP_1_KK": "1+kk", "DISP_1_1": "1+1",
}


def _field(ad, prefix):
    for k, v in ad.items():
        if k == prefix or k.startswith(prefix + "("):
            return v
    return None


def fetch(cfg, known_ids):
    out, seen = [], set()
    for page in range(1, PAGES + 1):
        html = get_text(LIST.format(price_to=cfg["budget"]["hard_max"], area=cfg["flat"]["min_area"], page=page))
        m = re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', html, re.S)
        if not m:
            raise RuntimeError("bezrealitky page layout changed: no __NEXT_DATA__")
        cache = json.loads(m.group(1))["props"]["pageProps"]["apolloCache"]
        ads = [v for k, v in cache.items() if k.startswith("Advert:")]
        new = [a for a in ads if a["id"] not in seen]
        if not new:
            break
        for ad in new:
            seen.add(ad["id"])
            item = _normalise(ad, cache)
            if item["id"] not in known_ids:
                # The list has no date; the advert's own page does ("Vystaven 14. 12. 2026").
                details = _details(item["url"])
                item.update(details, detail_keys=sorted(details))
            out.append(item)
        total = next(
            (v.get("totalCount", 0) for k, v in cache.get("ROOT_QUERY", {}).items()
             if k.startswith("listAdverts(") and "discountedOnly" not in k),
            0,
        )
        if page * 15 >= total:
            break
    return out


def _details(url):
    try:
        m = NEXT_DATA.search(get_text(url))
        ad = json.loads(m.group(1))["props"]["pageProps"]["origAdvert"]
    except Exception as e:  # one broken advert must not stop the run
        return {"detail_error": str(e)}
    return read_advert(ad)


def read_advert(ad):
    """The fields only the advert's own page has."""
    out = {"parser": PARSER}
    if ad.get("datePosted"):
        out["published"] = datetime.fromtimestamp(int(ad["datePosted"]), timezone.utc).date().isoformat()
    equipped = (ad.get("equipped") or "").upper()
    if equipped:
        out["furnished"] = "no" if equipped.startswith("NE") else "part" if equipped.startswith("CAST") else "yes"
    # The site asks owners for service charges and energy charges apart, each with a note.
    service, energy = ad.get("serviceCharges") or 0, ad.get("utilityCharges") or 0
    notes = [n.strip() for n in (ad.get("utilityChargesNote"), ad.get("serviceChargesNote")) if n and n.strip()]
    money = fees.read(about=notes, text=ad.get("description") or "", rent=ad.get("price") or None, stated=ad.get("charges") or None,
                      stated_energy=True if energy > 1 else False if service > 1 else None)
    # The list gave the site's own total. The advert's page says what that total covers, what the owner priced
    # apart in a note, and what the text says when the fields were left empty.
    if money["fees_known"]:
        out.update(money)
        if ad.get("charges") and service > 1:
            # "300 Kč/osobu" beside the service charge: the owner filled in one person's share.
            whole, size = fees.per_person(service, ad.get("serviceChargesNote"))
            out["fees"], out["fees_people"] = money["fees"] + whole - service, size or money["fees_people"]
    out["fees_note"] = " · ".join(notes) or None
    if ad.get("description"):
        out["description"] = ad["description"][:600]
        # The site keeps owners' details behind its sign-in; only what the owner wrote in the text is read.
        if rented_by_room(ad["description"]):
            out["roommate"] = True
        if c := contact(text=ad["description"]):
            out["contact"] = c
    return out


def _normalise(ad, cache):
    tags = _field(ad, "tags") or []
    address = _field(ad, "address") or ""
    outdoor, garden = outdoor_flags(" ".join(tags))
    img_ref = (ad.get("mainImage") or {}).get("__ref")
    img = None
    if img_ref and img_ref in cache:
        img = next((v for k, v in cache[img_ref].items() if k.startswith("url")), None)
    charges = ad.get("charges")
    gps = ad.get("gps") or {}
    return {
        "id": f"bezrealitky:{ad['id']}",
        "source": "bezrealitky",
        "url": f"https://www.bezrealitky.cz/nemovitosti-byty-domy/{ad['uri']}",
        "title": _field(ad, "imageAltText"),
        "rent": int(ad.get("price") or 0),
        "fees": charges,
        # bezrealitky makes owners fill in fees; 0 or missing usually means
        # "not filled in", not "free".
        "fees_known": bool(charges),
        "area": ad.get("surface"),
        "layout": LAYOUTS.get(ad.get("disposition")),
        "district": address.replace(", Jihomoravský kraj", ""),
        "lat": gps.get("lat"),
        "lon": gps.get("lng"),
        "private": True,
        "roommate": bool(ad.get("roommate")),
        "outdoor": outdoor,
        "garden": garden,
        "furnished": furnishing(" ".join(tags)),   # tags: Vybaveno / Částečně vybaveno / Nevybaveno
        "tags": tags,
        "image": img,
    }
