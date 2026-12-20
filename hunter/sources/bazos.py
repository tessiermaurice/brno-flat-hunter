"""reality.bazos.cz: classifieds, lots of private landlords, free-text only."""

import html as htmllib
import re

from ..http import get_text
from ..text import furnishing, looks_like_agency, outdoor_flags, parse_area, parse_fees, parse_layout

BASE = "https://reality.bazos.cz"
# 602 00 = Brno centre, 5 km around it.
LIST = BASE + "/pronajmu/byt/{offset}?hlokalita=60200&humkreis=5&cenado={price_to}&order="
PAGES = 6
# Raise this when the detail parsing changes: every stored advert is then read again once.
PARSER = 2
CARD = re.compile(r'<div class="inzeraty inzeratyflex">(.*?)<div class="inzeratyakce">', re.S)


def _clean(s):
    return htmllib.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def fetch(cfg, known_ids):
    out, seen = [], set()
    for page in range(PAGES):
        offset = f"{page * 20}/" if page else ""
        html = get_text(LIST.format(offset=offset, price_to=cfg["budget"]["hard_max"]))
        cards = CARD.findall(html)
        if not cards:
            break
        for c in cards:
            item = _parse_card(c)
            if item and item["id"] in seen:
                continue   # bazos repeats promoted adverts on every page: read each one once
            if item:
                seen.add(item["id"])
            if item and item["id"] not in known_ids:
                details = _details(item["url"])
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
    fees, known = parse_fees(text)
    return {
        "id": f"bazos:{m.group(2)}",
        "source": "bazos",
        "url": BASE + m.group(1),
        "title": title,
        "rent": rent,
        "fees": fees,
        "fees_known": known,
        "area": parse_area(text),
        "layout": parse_layout(text),
        "district": lok.replace("\n", " "),
        "private": not looks_like_agency(text),
        "outdoor": outdoor,
        "garden": garden,
        "description": popis[:600],
        "image": img.group(1) if img else None,
        "published": f"{d.group(3)}-{int(d.group(2)):02d}-{int(d.group(1)):02d}" if d else None,
    }


def _details(url):
    try:
        page = get_text(url)
    except Exception as e:
        return {"detail_error": str(e)}
    body = _clean((re.search(r'<div class=popisdetail>(.*?)</div>', page, re.S) or [None, ""])[1])
    if not body:
        return {}
    outdoor, garden = outdoor_flags(body)
    fees, known = parse_fees(body)
    extra = {
        "furnished": furnishing(body),   # from the whole text, before it is shortened for storage
        "description": body[:600],
        "outdoor": outdoor,
        "garden": garden,
        "private": not looks_like_agency(body),
    }
    if known:
        extra.update(fees=fees, fees_known=True)
    if area := parse_area(body):
        extra["area"] = area
    if layout := parse_layout(body):
        extra["layout"] = layout
    return extra
