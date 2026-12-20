"""flatio.cz: furnished flats let by the month, services and internet in the price, booked on the site.

What is different from the other sites:
- The price is the site's lowest price for 30 days. Other months can cost more, and Flatio adds a one-off
  service fee of its own at booking, shown only once dates are picked.
- An owner is reached through the site: no phone, no e-mail, a first name and an initial.
- The site gives bedrooms, not a layout, so the layout is kept only when the owner wrote one ("Byt 1+kk").
- Each offer has a shortest stay and some a longest one (stay_min_days, stay_max_days).
- Owners and firms both let here and the site does not say which, so "private" is left unknown (None).
- No publication date is shown, so the age counts from the day the advert was first seen.
- A flat can be booked far ahead: available_from says when it is free, and that can be more than a year away.
- The pages have no price or size filter, so offers over budget.hard_max or under flat.min_area are left out
  here, before their own page is asked for.

Only part of the offers can be read. A search page (/s/Brno) holds 34 offers and carries 8 of them; the
rest come from /api/, which the site's robots.txt closes to robots, so it is left alone. Two landing pages
carry whole cards instead: the 60 offers the site ranks first in Brno, and every offer in Brno-střed. With
the 8 newest of each search page that was 73 of the site's 90 Brno offers (rooms included) on 2026-12-20.
"""

import html as htmllib
import json
import re
import urllib.error

from ..http import get_text
from .. import fees
from ..text import rented_by_room, contact, fold, furnishing, outdoor_flags, parse_area, parse_layout

SEARCH = "https://www.flatio.cz/s/Brno?order=newest"
PAGES = 3    # search pages, 8 readable offers each; past the last one the site shows the first again, which ends the search
# Landing pages: every card is in the page itself. They are kept copies, not made on the spot: on 2026-12-20
# the big one was a day behind (8 of its 56 dates and 2 of its prices). So the search is read first and the
# big page last, and an offer shown on several pages keeps what the freshest one says.
LISTS = ("https://www.flatio.cz/i/pronajem-bytu-brno-stred", "https://www.flatio.cz/i/pronajem-bytu-brno")
# Raise this when read_advert reads something new: stored adverts are then read again once.
PARSER = 1
CARD_SPLIT = re.compile(r'<div class="(?:offer-of-day )?offer-card"')
# Rooms have /pronajem/pokoje/ in their address and are left out here.
LINK = re.compile(r'href="(https://www\.flatio\.cz/pronajem/bytu/(\d+)-[^"#?]*)"')
# The site's line on every card. Its advert pages say the same as "Služby a internet v ceně nájmu".
INCLUDED = "Včetně všech služeb"


def _clean(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _first(pattern, text):
    m = re.search(pattern, text, re.S)
    return _clean(m.group(1)) if m else ""


def fetch(cfg, known_ids):
    out, seen, searched, more = [], set(), set(), True
    pages = [(SEARCH + (f"&page={n}" if n > 1 else ""), True) for n in range(1, PAGES + 1)] + [(url, False) for url in LISTS]
    for url, search in pages:
        if search and not more:
            continue
        try:
            html = get_text(url)
        except urllib.error.HTTPError as e:
            if search and searched and e.code == 404:
                more = False   # past the last page of the search
                continue
            raise
        chunks = CARD_SPLIT.split(html)[1:]
        numbers = {m.group(1) for m in (re.search(r'data-id="(\d+)"', c[:300]) for c in chunks) if m}   # flats and rooms
        if search and searched and numbers <= searched:
            more = False   # nothing the search has not shown already
            continue
        if not numbers:
            raise ValueError(f"no offers on {url}")   # the page changed: say so, do not report its flats gone
        if search:
            searched |= numbers
        for item in (parse_card(c) for c in chunks):
            if not item or item["id"] in seen:
                continue
            seen.add(item["id"])
            if not _wanted(item, cfg):
                continue   # decided by the freshest card: a staler copy further on does not bring it back
            if item["id"] not in known_ids:
                details = _details(item["url"], item["rent"])
                item.update({k: v for k, v in details.items() if v is not None}, detail_keys=sorted(details))
            out.append(item)
    return out


def _wanted(item, cfg):
    """What the other sites' own search filters do: nothing over the budget, nothing under the smallest size.

    These pages have no such filter, and every price here already holds the services, so a card over the
    limit can never fit. Leaving it out also spares the site a request for its page.
    """
    return item["rent"] <= cfg["budget"]["hard_max"] and (item["area"] is None or item["area"] >= cfg["flat"]["min_area"])


def _iso(czech_date):
    m = re.search(r"(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})", czech_date or "")
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


def parse_card(c):
    m = LINK.search(c)
    data = re.search(r'data-offer-data="([^"]+)"', c)
    if not m or not data:
        return None   # a room, or not an offer at all
    try:
        offer = json.loads(htmllib.unescape(data.group(1)))
    except ValueError:
        return None
    if offer.get("type") != "apartment":
        return None
    end = c.find("</div>", c.find("price__benefits") + 1)
    c = c[:end] + "</div>" if "price__benefits" in c and end > 0 else c   # a card ends there; the last one runs on into the page
    # "Byt ve městě Brno" is the site's line, the same on most cards; the next one is the owner's own headline.
    title = _first(r'<span class="u-text-ellipsis">(.*?)</span>', c) or _first(r'class="text u-fs-large[^"]*">(.*?)</span>', c)
    specs = " ".join(_clean(s) for s in re.findall(r'class="offer-card-specs__item">(.*?)</span>', c, re.S))
    price = re.search(r"(\d[\d ]*) Kč", _first(r'class="price__total">(.*?)</span>', c).replace("\u00a0", " "))
    rent = int(price.group(1).replace(" ", "")) if price else 0
    benefits = re.search(r'class="price__benefits[^"]*">(.*?)</div>', c, re.S)   # "Včetně všech služeb", "Bez kauce"
    benefits = " · ".join(filter(None, (_clean(b) for b in re.findall(r"<span>(.*?)</span>", benefits.group(1), re.S)))) if benefits else ""
    money = fees.read(notes=[benefits], rent=rent or None)
    img = re.search(r'<figure class="offer-carousel__slide">\s*<img src="([^"]+)"', c)
    return {
        "id": f"flatio:{m.group(2)}",
        "source": "flatio",
        "url": m.group(1),
        "title": title,
        "rent": rent,
        "fees": money["fees"],
        "fees_known": money["fees_known"],
        "fees_note": benefits or None,
        "area": parse_area(specs.replace("m 2", "m2")),
        "layout": parse_layout(title),
        "district": "Brno",   # the card names no district; the advert's own page does
        "city": (offer.get("location") or {}).get("city_just_name") or None,
        "private": None,      # owners and firms both let here, and the site does not say which
        "outdoor": False,
        "garden": False,
        "image": htmllib.unescape(img.group(1)) if img else None,
        # Read from the card on every scan, because the date moves as the flat gets booked.
        "available_from": _iso(_first(r'class="price__period[^"]*">(.*?)</div>', c)),
    }


def _details(url, rent=None):
    try:
        return read_advert(get_text(url), rent)
    except Exception as e:  # one broken advert must not stop the run
        return {"detail_error": str(e)}


def _described(page):
    """The page's own description of the flat for search engines (schema.org Apartment): every field in one place."""
    for block in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S):
        try:
            data = json.loads(block, strict=False)
        except ValueError:
            continue
        for thing in (data.get("@graph") or [data]) if isinstance(data, dict) else []:
            kinds = thing.get("@type") if isinstance(thing, dict) else None
            if isinstance(thing, dict) and thing.get("offers") and "Product" in (kinds if isinstance(kinds, list) else [kinds]):
                return thing
    raise ValueError("no advert on the page")


def _floor(level):
    """"5. nadzemní podlaží (4. patro)" is floor 4, "1. nadzemní podlaží (přízemí)" floor 0."""
    v = fold(level)
    m = re.search(r"\((\d+)\.\s*patro\)", v)
    if m:
        return int(m.group(1))
    if "prizemi" in v:
        return 0
    m = re.search(r"(\d+)\.\s*podzemni", v)
    return -int(m.group(1)) if m else None


def read_advert(page, rent=None):
    """The fields only the advert's own page has."""
    ad = _described(page)
    offer = ad.get("offers") or {}
    props = {p.get("propertyID"): p.get("value") for p in (ad.get("additionalProperty") or []) + (offer.get("additionalProperty") or [])
             if isinstance(p, dict)}
    name = _clean(ad.get("name"))
    desc = _first(r'class="text offer-description__text"[^>]*>(.*?)</p>', page) or _clean(ad.get("description"))
    full = f"{name}. {desc}"
    included = props.get("utilitiesIncluded") is True
    deposit = props.get("securityDeposit")
    notes = ["Služby a internet v ceně nájmu"] if included else []
    if isinstance(deposit, (int, float)):
        notes.append(f"Kauce {int(deposit):,} Kč".replace(",", " "))
    stay = offer.get("leaseLength") or {}
    # "Byt k pronájmu - Brno-Střed - Zábrdovice": the district and, for some flats, the neighbourhood. Never a street.
    where = _first(r'<h2 class="title">\s*[^<]*?k pronájmu\s+-\s+(.*?)</h2>', page)
    # A balcony or terrace is in the site's own list of what the flat has; in the owner's text a terrace can be
    # the pub's next door. A garden has no line in that list, so it is looked for in the text.
    amenities = " ".join(str(a.get("name") or "") for a in ad.get("amenityFeature") or [] if isinstance(a, dict) and a.get("value") is True)
    outdoor, garden = outdoor_flags(amenities)[0], outdoor_flags(full)[1]
    geo = ad.get("geo") or {}
    size = (ad.get("floorSize") or {}).get("value")
    out = {
        "parser": PARSER,
        # The site's own field settles it: services, energy and internet are in the price, whatever the owner's text adds.
        **(fees.read(notes=[INCLUDED], rent=rent or None) if included else fees.read(text=desc, rent=rent or None)),
        "fees_note": " · ".join(notes) or None,
        "area": float(size) if isinstance(size, (int, float)) and size else None,
        "layout": parse_layout(name) or parse_layout(desc),
        "district": ", ".join(p.strip() for p in where.split(" - ") if p.strip()) or None,
        "city": (ad.get("address") or {}).get("addressLocality") or None,
        "furnished": "yes" if props.get("furnished") is True else furnishing(full),
        "floor": _floor(ad.get("floorLevel")),
        "description": desc[:600],
        # In days. An offer capped at 180 days is a stopgap, not a home.
        "stay_min_days": stay.get("minValue") if isinstance(stay.get("minValue"), int) else None,
        "stay_max_days": stay.get("maxValue") if isinstance(stay.get("maxValue"), int) else None,
        # The owner as the page names them ("Ondřej V."); messages go through the site.
        "contact": contact(name=_first(r'class="owner-info__name"[^>]*>(.*?)</a>', page), text=full),
        "outdoor": outdoor or None,
        "garden": garden or None,
    }
    # An offer filed as a flat can still be one room of it ("Pokoj k pronájmu v plně vybaveném bytě").
    if rented_by_room(full) or re.match(r"(pokoj|room)\b", fold(name)):
        out["roommate"] = True
    if isinstance(geo.get("latitude"), (int, float)) and isinstance(geo.get("longitude"), (int, float)):
        out["lat"], out["lon"] = float(geo["latitude"]), float(geo["longitude"])
    return out
