"""reality.idnes.cz: mostly agencies, with some flats that are on no other site.

The list page gives layout, size, street, rent and a photo. Fees, furnishing, the map
position and the description are only on the advert's own page, read once per advert.
The site shows no publication date, so the age counts from the day the advert was first seen.
"""

import html as htmllib
import re

from ..http import get_text
from .. import agency, fees
from ..text import rented_by_room, contact, fold, furnishing, outdoor_flags, parse_area, parse_layout

LISTS = [("flat", "https://reality.idnes.cz/s/pronajem/byty/brno/"), ("house", "https://reality.idnes.cz/s/pronajem/domy/brno/")]
PAGES = 30   # 25 adverts a page; the loop stops at the first page that brings nothing new
# Raise this when _details reads something new: stored adverts are then read again once.
PARSER = 6
CARD_SPLIT = '<div class="c-products__item'
LINK = re.compile(r'href="(https://reality\.idnes\.cz/detail/pronajem/(?:byt|dum)/[^"]*/([0-9a-f]{24})/)"')


def _clean(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s or "")).replace("\u200d", "")).strip()


def _first(pattern, text):
    m = re.search(pattern, text, re.S)
    return _clean(m.group(1)) if m else ""


def fetch(cfg, known_ids):
    out, seen = [], set()
    for kind, url, page in ((k, u, p) for k, u in LISTS for p in range(PAGES)):
        if (kind, url) in seen:
            continue    # this list has ended
        html = get_text(url + (f"?page={page}" if page else ""))
        cards = [parse_card(c) for c in html.split(CARD_SPLIT)[1:]]
        new = [c for c in cards if c and c["id"] not in seen]
        if not new:
            seen.add((kind, url))
            continue
        for item in new:
            item["kind"] = kind
            seen.add(item["id"])
            if item["id"] not in known_ids:
                details = _details(item["url"], item["rent"])
                # The size in the advert's own table beats the one in the title.
                item.update({k: v for k, v in details.items() if v is not None}, detail_keys=sorted(details))
                brand = item.pop("brand", None)
                if brand and not item["private"]:
                    item["contact"] = {**(item.get("contact") or {"name": None, "phones": [], "emails": []}), "company": brand}
            else:
                item.pop("brand", None)
            out.append(item)
    return out


def parse_card(c):
    m = LINK.search(c)
    if not m:
        return None   # an advertising tile between the adverts
    title = _first(r'<h2 class="c-products__title">(.*?)</h2>', c)
    badges = " ".join(_clean(b) for b in re.findall(r'badges__item--grey[^>]*>(.*?)</span>', c, re.S))
    outdoor, garden = outdoor_flags(badges)
    img = re.search(r'data-src="([^"]+)"', c)
    return {
        "id": f"idnes:{m.group(2)}",
        "source": "idnes",
        "url": m.group(1),
        "title": title,
        "rent": int(re.sub(r"\D", "", _first(r'<p class="c-products__price">(.*?)</p>', c)) or 0),
        "fees": None,
        "fees_known": False,
        "area": parse_area(title),
        "layout": parse_layout(title),
        "district": _first(r'<p class="c-products__info">(.*?)</p>', c),
        # The list names who placed the advert: an agency, or "soukromník" (a private owner).
        "private": fold(_first(r'data-brand="([^"]*)"', c)) in ("", "soukromnik"),
        "brand": _first(r'data-brand="([^"]*)"', c) or None,
        "outdoor": outdoor,
        "garden": garden,
        "image": img.group(1) if img else None,
    }


def _details(url, rent=None):
    try:
        return read_advert(get_text(url), rent)
    except Exception as e:  # one broken advert must not stop the run
        return {"detail_error": str(e)}


def _iso(czech_date):
    m = re.match(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", czech_date or "")
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else None


def _furnished_row(value):
    """The advert table's own line: nezařízený / částečně zařízený / zařízený."""
    v = fold(value)
    if not v:
        return None
    return "no" if v.startswith(("nezariz", "nevybav")) else "part" if "castecne" in v else "yes" if re.search(r"zarizen|vybaven", v) else None


def _raw_desc(page):
    m = re.search(r'class="b-desc[^"]*"[^>]*>(.*?)</div>', page, re.S)
    return m.group(1) if m else ""


def read_advert(page, rent=None):
    """The fields only the advert's own page has."""
    rows = {fold(_clean(k)): _clean(v) for k, v in re.findall(r"<dt[^>]*>(.*?)</dt>\s*<dd[^>]*>(.*?)</dd>", page, re.S)}
    desc = _first(r'class="b-desc[^"]*"[^>]*>(.*?)</div>', page)
    notes = [v for k, v in rows.items() if "poplat" in k or "poznamka k cene" in k]
    out = {
        "parser": PARSER,
        # Some adverts put rent and services together in the headline price and split them in the text
        # ("Nájemné: 19 500 Kč ... Zálohy: 4 500 Kč"): the rent named there is kept as rent_in_text, and the
        # total is worked out from it when scoring.
        **fees.read(notes=notes, text=desc, rent=rent or None),
        "fees_note": " · ".join(notes) or None,
        # The description's own line breaks: without them "kauce … včetně služeb<br>Provize RK: 1 nájem" runs together.
        **agency.read("\n".join([*notes, *(f"{k}: {v}" for k, v in rows.items() if "proviz" in k),
                                 *(_clean(x) for x in re.split(r"<br\s*/?>|</p>|</li>", _raw_desc(page)))])),
        "area": parse_area(rows.get("uzitna plocha", "").replace("m 2", "m2")),
        "furnished": _furnished_row(rows.get("vybaveni")) or furnishing(desc),
        "available_from": _iso(rows.get("datum nastehovani")),
        "description": desc[:600],
        # The agent named on the advert: name, phone and e-mail as the page shows them to everyone.
        "contact": contact(name=_first(r'class="b-author__title[^"]*"[^>]*>(.*?)</(?:h\d|p|div)>', page),
                           phones=re.findall(r'href="tel:([^"]+)"', page)[:2],
                           emails=[e for e in re.findall(r'href="mailto:([^"?]+)', page) if "idnes" not in e][:1], text=desc),
    }
    if rented_by_room(desc):
        out["roommate"] = True
    if any(k.startswith(("balkon", "lodzie", "terasa")) for k in rows):
        out["outdoor"] = True
    if any(k.startswith(("zahrad", "predzahrad")) for k in rows):
        out["garden"] = True
    floor = re.match(r"(-?\d+)\. patro", rows.get("podlazi", ""))
    if floor:
        out["floor"] = int(floor.group(1))
    elif fold(rows.get("podlazi", "")).startswith("prizemi"):
        out["floor"] = 0
    lat = re.search(r'[^a-z](?:lat|latitude)"?\s*[:=]\s*"?(4[89]\.\d+)', page)
    lon = re.search(r'(?:lng|lon|longitude)"?\s*[:=]\s*"?(1[67]\.\d+)', page)
    if lat and lon:
        out["lat"], out["lon"] = float(lat.group(1)), float(lon.group(1))
    return out
