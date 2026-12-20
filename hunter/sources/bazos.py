"""reality.bazos.cz: classifieds, lots of private landlords, free-text only."""

import html as htmllib
import re
import urllib.error

from ..http import get_text
from .. import agency, fees
from ..text import NEIGHBOURHOODS, address_from_text, street_spot, rented_by_room, contact, furnishing, looks_like_agency, outdoor_flags, parse_area, parse_layout

BASE = "https://reality.bazos.cz"
# 602 00 = Brno centre, 5 km around it.
# Flats to rent, sublets and houses, within 10 km of the centre (places outside the city are dropped when scoring).
LISTS = [BASE + "/pronajmu/" + kind + "/{offset}?hlokalita=60200&humkreis=10&cenado={price_to}&order=" for kind in ("byt", "podnajem", "dum")]
PAGES = 12
# Raise this when the detail parsing changes: every stored advert is then read again once.
PARSER = 9
CARD = re.compile(r'<div class="inzeraty inzeratyflex">(.*?)<div class="inzeratyakce">', re.S)


def _clean(s):
    return htmllib.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def fetch(cfg, known_ids):
    out, seen = [], set()
    pages = [(url, page) for url in LISTS for page in range(PAGES)]
    done = set()   # lists that have reached their end
    for url, page in pages:
        if url in done:
            continue
        offset = f"{page * 20}/" if page else ""
        try:
            html = get_text(url.format(offset=offset, price_to=cfg["budget"]["hard_max"]))
        except urllib.error.HTTPError as e:
            if page and e.code == 404:
                done.add(url)   # past the last page of results: bazos answers "not found", which is just the end
                continue
            raise
        cards = CARD.findall(html)
        if not cards:
            if url == LISTS[0] and not page:
                break
            done.add(url)
            continue
        for c in cards:
            item = _parse_card(c)
            if item:
                item["kind"] = "house" if "/dum/" in url else "flat"
            if item and item["id"] in seen:
                continue   # bazos repeats promoted adverts on every page: read each one once
            if item:
                seen.add(item["id"])
            if item and item["id"] not in known_ids:
                details = _details(item["url"], item["title"], item["rent"])
                # What the advert's own title says beats a number found further down the text.
                for key in ("layout", "area"):
                    if item[key]:
                        details.pop(key, None)
                if "detail_error" not in details:
                    details["parser"] = PARSER
                item.update(details, detail_keys=sorted(details))
            if item:
                out.append(item)
    return out


def _parse_card(c):
    m = re.search(r'<h2 class=nadpis><a href="(/inzerat/(\d+)/[^"]+)">(.*?)</a>', c)
    if not m:
        return None
    title = _clean(m.group(3))
    popis = _clean((re.search(r"<div class=popis>(.*?)</div>", c, re.S) or [None, ""])[1])
    price_txt = _clean((re.search(r'<div class="inzeratycena">(.*?)</div>', c, re.S) or [None, ""])[1])
    rent = int(re.sub(r"\D", "", price_txt) or 0)
    lok = _clean((re.search(r'<div class="inzeratylok">(.*?)</div>', c, re.S) or [None, ""])[1])
    img = re.search(r'<img src="([^"]+)"', c)
    # "[20.12. 2026]" next to the title. Bazos moves this date when the owner renews the advert.
    d = re.search(r"\[(\d{1,2})\.(\d{1,2})\.\s*(\d{4})\]", c)
    text = f"{title} {popis}"
    outdoor, garden = outdoor_flags(text)
    return {
        "id": f"bazos:{m.group(2)}",
        "source": "bazos",
        "url": BASE + m.group(1),
        "title": title,
        "rent": rent,
        **fees.read(text=text, rent=rent or None),
        "area": parse_area(text),
        "layout": parse_layout(text),
        # bazos gives a postcode; the advert's own words usually name the street and the neighbourhood
        "district": address_from_text(title, popis) or lok.replace("\n", " "),
        "city": re.sub(r"\s*\d{3}\s?\d{2}\s*$", "", lok.replace("\n", " ")).strip() or None,   # "Brno", "Brno venkov"
        "private": not looks_like_agency(text),
        "outdoor": outdoor,
        "garden": garden,
        "description": popis[:600],
        "image": img.group(1) if img else None,
        "published": f"{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}" if d else None,
    }


def _details(url, title="", rent=None):
    try:
        page = get_text(url)
    except Exception as e:
        return {"detail_error": str(e)}
    body = _clean((re.search(r'<div class=popisdetail>(.*?)</div>', page, re.S) or [None, ""])[1])
    if not body:
        return {}
    outdoor, garden = outdoor_flags(body)
    where = address_from_text(title, body)
    extra = {
        **fees.read(text=f"{title}. {body}", rent=rent or None),   # the whole advert, not the few lines the list shows
        **agency.read(f"{title}. {body}"),
        "furnished": furnishing(body),   # from the whole text, before it is shortened for storage
        "description": body[:600],
        **({"district": where} if where else {}),
        "outdoor": outdoor,
        "garden": garden,
        "private": not looks_like_agency(body),
        # bazos shows the name and phone only after its own phone check, which the bot never does:
        # only a number or e-mail the advertiser wrote into the text is read.
        "contact": contact(text=body),
    }
    # The advert's map link. Bazos places it by postcode, so it is a neighbourhood, not a house.
    spot = re.search(r"google\.com/maps/place/(4[89]\.\d+),(1[5-7]\.\d+)", page)
    if rented_by_room(body):
        extra["roommate"] = True
    if spot:
        extra.update(lat=float(spot.group(1)), lon=float(spot.group(2)), approx=True)
    # The street the advert names puts the pin far closer than the postcode does.
    street = (where or "").split(",")[0]
    if street and street not in NEIGHBOURHOODS:
        if at := street_spot(street, (extra["lat"], extra["lon"]) if spot else None):
            extra.update(lat=at[0], lon=at[1], approx="street")
    if area := parse_area(body):
        extra["area"] = area
    if layout := parse_layout(body):
        extra["layout"] = layout
    return extra
