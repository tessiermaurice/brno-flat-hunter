"""sreality.cz: the biggest Czech portal. Mostly agencies, some private owners."""

from ..http import get_json
from .. import agency, fees
from ..text import rented_by_room, contact, fold, furnishing, parse_area, parse_layout

API = "https://www.sreality.cz/api/v1/estates"
# category_sub_cb: 2=1+kk 3=1+1 16=atypical (rooms, 47, are left out) 4=2+kk 5=2+1 6=3+kk 7=3+1 8=4+kk 9=4+1 10=5+kk 11=5+1 12=6+
SEARCH = (
    API + "/search?category_main_cb={main}&category_type_cb=2&locality_district_id=72"
    "&category_sub_cb={sub}&price_to={price_to}&usable_area_from={area}"
    "&sort=-date&lang=cs&limit=60&offset={offset}"
)
# Flats (category 1), and houses (category 2): 37=family house 39=villa 40=turnkey 54=multi-generation house.
# Cottages (33 chata, 43 chalupa) are left out: weekend places, not homes.
KINDS = [("flat", 1, "2,3,4,5,6,7,8,9,10,11,12,16"), ("house", 2, "37,39,40,54")]
PAGES = 15
# Raise this when the detail parsing changes: every stored advert is then read again once.
PARSER = 7


def _detail_url(item):
    loc = item.get("locality") or {}
    layout = (item.get("category_sub_cb") or {}).get("name", "byt")
    place = "-".join(
        x for x in [loc.get("city_seo_name"), loc.get("citypart_seo_name"), loc.get("street_seo_name")] if x
    ) or "brno"
    kind = "dum" if (item.get("category_main_cb") or {}).get("value") == 2 else "byt"
    return f"https://www.sreality.cz/detail/pronajem/{kind}/{fold(layout).replace(' ', '-')}/{place}/{item['hash_id']}"


def fetch(cfg, known_ids):
    out = []
    for kind, main, sub in KINDS:
        for page in range(PAGES):
            data = get_json(SEARCH.format(main=main, sub=sub, price_to=cfg["budget"]["hard_max"], area=cfg["flat"]["min_area"], offset=page * 60))
            results = data.get("results") or []
            for item in results:
                out.append(dict(_normalise(item, known_ids), kind=kind))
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
        # A flat's category is its layout ("2+kk"); a house's is its type ("Rodinný"): its layout is in the words, if at all.
        "layout": (item.get("category_sub_cb") or {}).get("name") if (item.get("category_main_cb") or {}).get("value", 1) == 1
        else parse_layout(item.get("advert_name")),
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
    # Two fields say what comes on top of the rent: the price note ("+ zálohy na služby 1000 Kč a přepis
    # elektřiny a plynu na nájemce") and the monthly living costs ("3 500 Kč"). They are read apart,
    # because the second often just repeats the first.
    notes = [str(d.get(k) or "").strip() for k in ("price_note", "cost_of_living")]
    desc = d.get("advert_description") or ""
    return {
        "area": d.get("usable_area") or None,
        **fees.read(notes=notes, text=desc, rent=int(d.get("price_czk") or 0) or None),
        "fees_note": " · ".join(n for n in notes if n) or None,
        # The site's own commission fields, else the advert's words ("provize 1 nájem + DPH")
        **agency.read("\n".join([*notes, desc]), stated=d.get("commission") or None, none=d.get("tenant_not_pay_commission") is True),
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
        "contact": _contact(d, desc),
        "roommate": rented_by_room(desc) or None,   # read from the whole text, before it is shortened
    }


def _contact(d, desc):
    """The broker the advert names (the site shows this to every visitor)."""
    user, premise = d.get("user") or {}, d.get("premise") or {}
    return contact(name=user.get("user_name"), company=premise.get("name"),
                   phones=[p.get("phone") for p in user.get("user_phones") or []], emails=[user.get("user_email")], text=desc)
