"""sreality.cz: the biggest Czech portal. Mostly agencies, some private owners."""

from ..http import get_json
from ..text import fold, furnishing
from ..text import parse_area, parse_fees

API = "https://www.sreality.cz/api/v1/estates"
# category_sub_cb: 4=2+kk 5=2+1 6=3+kk 7=3+1 8=4+kk 9=4+1 10=5+kk 11=5+1 12=6+
SEARCH = (
    API + "/search?category_main_cb=1&category_type_cb=2&locality_district_id=72"
    "&category_sub_cb=4,5,6,7,8,9,10,11,12&price_to={price_to}&usable_area_from={area}"
    "&sort=-date&lang=cs&limit=60&offset={offset}"
)
PAGES = 6
# Raise this when the detail parsing changes: every stored advert is then read again once.
PARSER = 3


def _detail_url(item):
    loc = item.get("locality") or {}
    layout = (item.get("category_sub_cb") or {}).get("name", "byt")
    place = "-".join(
        x for x in [loc.get("city_seo_name"), loc.get("citypart_seo_name"), loc.get("street_seo_name")] if x
    ) or "brno"
    return f"https://www.sreality.cz/detail/pronajem/byt/{layout}/{place}/{item['hash_id']}"


def fetch(cfg, known_ids):
    out = []
    for page in range(PAGES):
        data = get_json(SEARCH.format(price_to=cfg["budget"]["hard_max"], area=cfg["flat"]["min_area"], offset=page * 60))
        results = data.get("results") or []
        for item in results:
            out.append(_normalise(item, known_ids))
        total = (data.get("pagination") or {}).get("total", 0)
        if (page + 1) * 60 >= total or not results:
            break
    return out


def _normalise(item, known_ids):
    loc = item.get("locality") or {}
    lid = f"sreality:{item['hash_id']}"
    images = item.get("advert_images_all") or []
    img = images[0]["advert_image_sdn_url"] if images else None
    listing = {
        "id": lid,
        "source": "sreality",
        "url": _detail_url(item),
        "title": item.get("advert_name"),
        "rent": int(item.get("price_czk") or 0),
        "area": parse_area(item.get("advert_name")),
        "layout": (item.get("category_sub_cb") or {}).get("name"),
        "district": ", ".join(x for x in [loc.get("citypart"), loc.get("quarter"), loc.get("street")] if x),
        "lat": loc.get("gps_lat"),
        "lon": loc.get("gps_lon"),
        "private": not item.get("premise_id"),
        "image": ("https:" + img) if img and img.startswith("//") else img,
    }
    # The detail call is the expensive part, so only make it for listings we
    # have not seen. Known ones keep the details stored from their first run.
    if lid not in known_ids:
        details = _details(item["hash_id"])
        listing.update(details, detail_keys=sorted(details))
    return listing


def _details(hash_id):
    try:
        d = get_json(f"{API}/{hash_id}").get("result") or {}
    except Exception as e:  # one broken listing must not stop the run
        return {"detail_error": str(e)}
    note = " ".join(str(d.get(k) or "") for k in ("price_note", "cost_of_living"))
    desc = d.get("advert_description") or ""
    fees, known = parse_fees(note)
    if not known:
        fees, known = parse_fees(desc)
    return {
        "area": d.get("usable_area") or None,
        "fees": fees,
        "fees_known": known,
        "fees_note": note.strip() or None,
        "outdoor": bool(d.get("balcony") or d.get("loggia") or d.get("terrace")),
        "garden": bool(d.get("garden_area")),
        # The site has its own field (Ano / Ne / Částečně); the advert's words are the fallback.
        "furnished": {"ano": "yes", "ne": "no", "castecne": "part"}.get(fold((d.get("furnished") or {}).get("name")))
        or furnishing(desc),
        "floor": d.get("floor_number"),
        "available_from": d.get("ready_date"),
        "published": d.get("since") or None,
        "parser": PARSER,
        "description": desc[:600],
    }
