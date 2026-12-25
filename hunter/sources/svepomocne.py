"""realitysvepomocne.cz: flats let by their owners, no agencies. Some are on bazos too, some nowhere else.

One list holds every Brno advert of the site (sales, rooms, offices, cottages); the flats to rent are picked out,
and those over budget.hard_max or under flat.min_area are left out before their own page is asked for.

What is different from the other sites:
- Writing to an owner needs a paid account on the site (499 Kč for six months in December 2026), so an advert
  shows no phone and no e-mail. One the owner wrote into the text is kept.
- The site shows no date, and an advert can stay in the list for months. Adverts are numbered in the order
  they were placed, and the address of some ends in the second they were placed: that is read as the
  publication date. Any other advert was placed no later than the next dated one numbered above it, and that
  day is given as published_by: the advert is at least that old. Nothing reads published_by yet (score.set_age
  could, as one more date to take the earliest of). Adverts numbered below OLD are left out.
- The map position is worked out from the address the owner gave. With no street in it, the pin is the
  middle of the district and the advert is marked approx, like a postcode-only advert of bazos.
- A ground floor is not shown at all (the floor line is missing), so floor is never 0 here.
"""

import html as htmllib
import re
from datetime import datetime, timezone

from ..http import get_text
from .. import fees
from ..store import prague
from ..text import rented_by_room, contact, fold, furnishing, outdoor_flags, parse_area, parse_layout

SITE = "https://www.realitysvepomocne.cz"
LIST = SITE + "/mesto/brno"
PAGES = 15   # 10 adverts a page, 7 pages in December 2026; a page past the last comes back empty, which ends the loop
# Raise this when read_advert reads something new: stored adverts are then read again once.
PARSER = 2
# The site's first few thousand adverts (numbers up to about 24 000; today's are past 170 000) are still listed
# with the rents of years ago: a 2+kk of 47 m² for 13 000 Kč. They are not offers any more.
OLD = 100000
CARD_SPLIT = '<div class="item-listing-wrap'
LINK = re.compile(r'<h2 class="item-title">\s*<a href="(/nemovitost/([^"]+))"[^>]*>(.*?)</a>', re.S)
# Not part of an address line a person would say: the county, the region, the postcode, the country.
NOT_PLACE = re.compile(r"okres |.* kraj$|\d{3} ?\d{2}$|cesko$|czechia$|southeast$|jihovychod$|brno$")
# An owner with two flats may put both in one advert ("Dispozice: 1+kk, 2+kk"), one after the other in the text.
# The price boxes are the first flat's, so only the text up to where the second one starts is read.
NEXT_FLAT = re.compile(r"(?:nabízíme|nabízím|pronajímáme) (?:také|i|ještě)\b|\bdále nabízíme|\b(?:další|druhý) byt\b", re.I)
# Brno's quarters. An address that names only these and a district has no street in it.
QUARTERS = {fold(q.strip()) for q in (
    "Bohunice, Bosonohy, Brněnské Ivanovice, Bystrc, Černá Pole, Černovice, Chrlice, Dolní Heršpice, Dvorska, Holásky, "
    "Horní Heršpice, Husovice, Ivanovice, Jehnice, Jundrov, Kníničky, Kohoutovice, Komárov, Komín, Královo Pole, Lesná, "
    "Líšeň, Maloměřice, Medlánky, Město Brno, Mokrá Hora, Nový Lískovec, Obřany, Ořešín, Pisárky, Ponava, Přízřenice, "
    "Řečkovice, Sadová, Slatina, Soběšice, Staré Brno, Starý Lískovec, Stránice, Štýřice, Trnitá, Tuřany, Útěchov, Veveří, "
    "Zábrdovice, Žabovřesky, Žebětín, Židenice, Juliánov, Štefánikova čtvrť, Divišova čtvrť, Vinohrady, Masarykova čtvrť").split(",")}


def _clean(s):
    return re.sub(r"\s+", " ", htmllib.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def _first(pattern, text):
    m = re.search(pattern, text, re.S)
    return _clean(m.group(1)) if m else ""


def _money(text):
    m = re.search(r"(\d[\d ]*)\s*Kč", (text or "").replace("\u00a0", " "))
    return int(m.group(1).replace(" ", "")) if m else 0


def _placed(slug):
    """The day an advert was placed, when its address ends in the time: ...-brno-cejl-1797489607."""
    m = re.search(r"-(1[5-9]\d{8})$", slug or "")
    return prague(datetime.fromtimestamp(int(m.group(1)), timezone.utc)).date().isoformat() if m else None


def fetch(cfg, known_ids):
    out, seen, dated, promised = [], set(), {}, None
    for page in range(1, PAGES + 1):
        # A page past the last one answers 200 with no adverts, so any error here is a real one and stops the reader.
        html = get_text(LIST + (f"?page={page}" if page > 1 else ""))
        if page == 1:
            said = re.search(r"(\d+) Nemovitost", _clean(html))   # "61 Nemovitostí bez provize" above the list
            promised = int(said.group(1)) if said else None
        html = html.split('id="sidebar"')[0]   # beside the list the site shows adverts from other towns
        fresh = False
        for chunk in html.split(CARD_SPLIT)[1:]:
            number, link = re.search(r'data-listid="(\d+)"', chunk), LINK.search(chunk)
            if not number or not link or int(number.group(1)) in seen:
                continue
            seen.add(int(number.group(1)))
            fresh = True
            if _placed(link.group(2)):
                dated[int(number.group(1))] = _placed(link.group(2))   # of any advert: a sale dates its neighbours as well
            item = parse_card(chunk)
            # Like the other sites' own search filters: nothing over the budget, nothing under the smallest size.
            if not item or item["rent"] > cfg["budget"]["hard_max"] or (item["area"] or cfg["flat"]["min_area"]) < cfg["flat"]["min_area"]:
                continue
            if item["id"] not in known_ids:
                details = _details(item["url"], item["rent"], item["fees"])
                item.update({k: v for k, v in details.items() if v is not None}, detail_keys=sorted(details))
            out.append(item)
        if not fresh:
            break
    # Said out loud, or a block page or a lost page would count this site's flats as gone.
    if not seen or (promised and len(seen) < promised - 2):
        raise ValueError(f"{len(seen)} adverts read from {LIST}, the site says {promised}")
    # No advert was placed after one with a higher number: that bounds the age of those whose address carries no time.
    for item in out:
        number = int(item["id"].split(":")[1])
        by = min((d for n, d in dated.items() if n > number), default=None)
        if by and item.get("published", "") > by:
            del item["published"]   # stamped again after it was placed (never seen so far): the bound is safer
        if by and not item.get("published"):
            item["published_by"] = by
        if "detail_keys" in item:
            # The first bound is the tightest: once the dated advert it came from is let and gone, the next one
            # is later. Named among the advert's own fields, so the store keeps the one it already has.
            item["detail_keys"] = sorted({*item["detail_keys"], "published_by"})
    return out


def _parts(address):
    return [p.strip() for p in (address or "").split(",") if p.strip()]


def _place(address):
    """"317/55, Dukelská třída, Husovice, Brno-sever, Brno, okres Brno-město, Jihomoravský kraj, 614 00, Česko"
    as a person says it: "Dukelská třída 317/55, Husovice, Brno-sever"."""
    parts, number = [], None
    for p in _parts(address):
        if re.fullmatch(r"\d+[a-z]?(/\d+[a-z]?)?", p):
            number = p                      # the house number stands before its street
        elif not NOT_PLACE.match(fold(p)):
            parts.append(f"{p} {number}" if number else p)
            number = None
    return ", ".join(parts) or ("Brno" if _in_brno(address) else "")


def _in_brno(address):
    """The city itself, not a village of the county around it ("okres Brno-venkov")."""
    return any(re.match(r"brno(\b|$)", fold(p)) for p in _parts(address))


def _has_street(address):
    return any(not fold(p).startswith("brno") and fold(p) not in QUARTERS for p in _parts(_place(address)))


def parse_card(c):
    number, link = re.search(r'data-listid="(\d+)"', c), LINK.search(c)
    if not number or not link:
        return None   # not an advert
    price = _first(r'<li class="item-price">(.*?)</li>', c)
    if "měsíc" not in price or fold(_first(r'<li class="h-type">(.*?)</li>', c)) != "byt" or int(number.group(1)) < OLD:
        return None   # a sale, a room, an office, a cottage, a garden; or an advert years old
    title = _clean(link.group(3))
    address = _first(r'<address class="item-address">(.*?)</address>', c)
    charges = _money(_first(r'<li class="item-sub-price">(.*?)</li>', c))   # "Poplatky: 2 000 Kč"; 0 when the owner left it empty
    size = re.search(r'class="hz-figure">\s*(\d+(?:[.,]\d+)?)', c)
    img = re.search(r'<img src="(/advertImg/[^"]+)"', c)
    outdoor, garden = outdoor_flags(title)
    item = {
        "id": f"svepomocne:{number.group(1)}",
        "source": "svepomocne",
        "url": SITE + link.group(1),
        "title": title,
        "rent": _money(price),
        "fees": charges or None,
        "fees_known": bool(charges),
        "area": float(size.group(1).replace(",", ".")) if size else None,
        "layout": parse_layout(_first(r'<li class="h-dispozice">(.*?)</li>', c)) or parse_layout(title),
        "district": _place(address),
        "city": "Brno" if _in_brno(address) else None,
        "private": True,   # the site takes adverts from owners only
        "outdoor": outdoor,
        "garden": garden,
        "image": SITE + img.group(1) if img else None,
    }
    if _placed(link.group(2)):
        item["published"] = _placed(link.group(2))
    if not _has_street(address):
        item["approx"] = True   # the pin stands in the middle of the district
    return item


def _details(url, rent=None, charges=None):
    try:
        return read_advert(get_text(url), rent, charges)
    except Exception as e:  # one broken advert must not stop the run
        return {"detail_error": str(e)}


def _furnished_row(value):
    """The advert's own line: Nezařízený / Částečně zařízený / Zařízený."""
    v = fold(value)
    if not v:
        return None
    return "no" if v.startswith(("nezariz", "nevybav")) else "part" if "castecne" in v else "yes" if re.search(r"zarizen|vybaven", v) else None


def read_advert(page, rent=None, charges=None):
    """The fields only the advert's own page has."""
    if "<h1" not in page or 'id="property-detail-wrap"' not in page:
        raise ValueError("no advert on the page")
    rows = {fold(k).strip(" :"): _clean(v) for k, v in
            re.findall(r"<li[^>]*>\s*<strong>(.*?)</strong>(.*?)</li>", page.split('id="property-detail-wrap"')[1].split("</ul>")[0], re.S)}
    costs = {}   # the box beside the photos: Nájemné, Poplatky, Kauce
    for k, v in re.findall(r"<th>(.*?)</th>\s*<td[^>]*>(.*?)</td>", page, re.S):
        costs.setdefault(fold(_clean(k)), _money(v))
    # The site opens the owner's text with a line of its own, "Kauce: 25 000 Kč", when a deposit was filled in.
    # The costs box has it too, so it is cut off: the description is what the owner wrote.
    block = re.search(r'id="property-description-wrap".*?class="block-content-wrap"[^>]*>(.*?)</div>', page, re.S)
    desc = _clean(re.sub(r"^\s*<p>\s*<b>\s*Kauce:\s*</b>[^<]*</p>", "", block.group(1))) if block else ""
    equipment = ""
    if 'id="property-features-wrap"' in page:
        equipment = " ".join(_clean(x) for x in re.findall(r"<li>(.*?)</li>", page.split('id="property-features-wrap"')[1].split("</ul>")[0], re.S))
    notes = [f"{label}: {costs[key]:,} Kč".replace(",", " ") for key, label in (("poplatky", "Poplatky"), ("kauce", "Kauce")) if costs.get(key)]
    several = len(re.findall(r"\d\s*\+\s*(?:kk|\d)", rows.get("dispozice", ""))) > 1
    if several:
        cut = NEXT_FLAT.search(desc)
        desc = desc[:cut.start()].rstrip() if cut else desc
    outdoor, garden = outdoor_flags(f"{desc} {equipment}")
    out = {
        "parser": PARSER,
        # "Poplatky" is a field of the site's own form; an owner who left it at 0 may still name the charges in the text.
        **fees.read(text=desc, rent=rent or None, stated=costs.get("poplatky") or charges or None),
        "fees_note": " · ".join(notes) or None,
        # With no size field filled in, the owner's text usually says it ("nový byt 1,5+kk (40 m²)").
        "area": parse_area(rows.get("celkova podlahova plocha", "")) or parse_area(desc),
        "layout": (parse_layout(desc) if several else None) or parse_layout(rows.get("dispozice", "")),
        "furnished": _furnished_row(rows.get("zarizeni")) or furnishing(desc),
        "description": desc[:600],
        # Whatever the owner wrote into the text; the site itself shows a contact only to paying members.
        "contact": contact(text=desc),
        "outdoor": outdoor or None,
        "garden": garden or None,
    }
    if rented_by_room(desc):
        out["roommate"] = True
    if several:
        out["several_flats"] = True   # said on the page: the other flat of the advert is not scored
    floor = re.match(r"-?\d+$", rows.get("podlazi", ""))
    if floor:
        out["floor"] = int(floor.group(0))
    lat = re.search(r"latitude:\s*(4[89]\.\d+)", page)
    lon = re.search(r"longitude:\s*(1[67]\.\d+)", page)
    if lat and lon:
        out["lat"], out["lon"] = float(lat.group(1)), float(lon.group(1))
    return out
