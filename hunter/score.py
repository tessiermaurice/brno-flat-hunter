import math
import re
from datetime import date

from .text import fold, furnishing, place_pattern, under_roof


def total_cost(item, cfg):
    """(all-in monthly cost, the part of it that is an estimate).

    Rent plus the fees the advert states. What it does not state is estimated: all the fees when it gives
    no figure, or only the energy when it gives a figure and says electricity or gas come on top of it.
    """
    rent = item.get("rent") or 0
    est = cfg["fee_estimate"]
    area = item.get("area") or cfg["flat"]["min_area"]
    usual = int(est["base"] + est["per_m2"] * area)       # what a flat this size usually costs on top of the rent, all in
    if not (item.get("fees_known") and item.get("fees") is not None):
        return rent + usual, usual
    fees = int(item["fees"])
    guess = 0
    if item.get("energy_extra"):
        power = est["electricity_base"] + est["electricity_per_m2"] * area
        both = est["energy_base"] + est["energy_per_m2"] * area
        # "energy" is electricity and gas; "heating" is electricity that also heats the flat: the full bill either way
        guess = int({"electricity": power, "gas": both - power}.get(item["energy_extra"], both))
        # One figure "for services and energy" beside a sentence that the meters go to the tenant: when the figure
        # is already what such a flat usually costs all in, it is taken to hold that energy.
        if item.get("energy_unsure") and fees >= usual:
            guess = 0
    # Some adverts give rent and services together as the price and split them in the text
    # ("Nájemné: 19 500 Kč, zálohy 4 500 Kč"): then the price already is the total.
    if item.get("rent_in_text") and item["rent_in_text"] + fees == rent:
        fees = 0
    return rent + fees + guess, guess


def _km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def reject_reason(item, cfg):
    """Why this listing is out, or None if it is a candidate."""
    if not item.get("rent"):
        return "no price"
    if item.get("roommate") or item["rent"] < cfg["budget"]["min_rent"]:
        return "room in shared flat"
    title = fold(item.get("title")).strip()
    # A wanted advert ("Pár hledá byt"), not a landlord looking for a tenant ("hledám nájemníka").
    if re.search(r"\bhled(a|am|ame|aji)\b|\bshani(m|me)\b|\bpoptav", title) and not re.search(r"najem(ni|ce)|pronaj|nabiz|podnajem", title):
        return "someone looking for a flat"
    # Or said in the text under a plain title ("Dlouhodobý pronájem": "sháníme dlouhodobý pronájem domu nebo chalupy").
    # First person only: "Hledáte k pronájmu byt?" is a landlord talking to you.
    first = re.split(r"[.!?\n]", fold(item.get("description"))[:300])[:2]
    if any(re.search(r"\b(?:hledam\w*|hledame|hledaji|shan[iy]m\w*|poptavam\w*)\b[^.?]{0,80}\b(?:pronaj\w*|najem|podnajem)\w*\s+(?:\w+\s+){0,2}(?:domu|domek|bytu|byt|chalup\w*)\b", s)
           and not re.search(r"najemni(?:k|c)\w*|najemc\w*|zajemc\w*", s) for s in first):
        return "someone looking for a flat"
    if "other_layout_points" not in cfg["flat"] and item.get("layout") not in cfg["flat"]["layouts"]:
        return f"layout {item.get('layout') or '?'}"   # only when the config lists the layouts it wants
    # A room, whatever layout the text mentions ("pokoj v bytě 3+1"). "Byt s pokojem" and "3 pokoje" are flats.
    if re.search(r"^pokoj\b|(pronaj\w*|podnaj\w*|nabiz\w*|voln\w+|zarizen\w+|vybaven\w+|studentsk\w+|samostatn\w+)\s+pokoj(e|u)?\b"
                 r"|\bpokoj(e|u)?\s+(v|ve)\s+\w*\s*(byt|vil|dom)|hled\w+\s+(\w+\s+){0,2}spolubydl|^spolubydl", title):
        return "room in shared flat"
    if item.get("area") is not None and item["area"] < cfg["flat"]["min_area"]:
        return f"{item['area']:.0f} m²"
    if item.get("city") and fold(item["city"]) != "brno":
        return f"not Brno ({item['city']})"
    if item["total"] > cfg["budget"]["hard_max"]:
        return f"{item['total']} Kč total"
    if cfg["extras"]["exclude_agencies"] and item.get("private") is False:
        return "agency"
    if item.get("lat") and item.get("lon"):
        lat, lon = cfg["location"]["center"]
        if _km(item["lat"], item["lon"], lat, lon) > 9:
            return "too far out"
    return None


def reputation(item, cfg):
    """(place, points off) when the advert's address line names a listed street or district."""
    # Whole names only: "Stará" must not match "Staré Brno", so each part of the address
    # ("Zábrdovice, Příční 12", "U Leskavy, Brno - Starý Lískovec") is compared as a name.
    names = [n.strip() for n in re.split(r"[,\-–]", fold(item.get("district")))]
    # An advert with no street in its address line (bazos gives a postcode): a street it names in its own
    # words counts too, but only when written as a street ("ulice Cejl", "ul. Příční").
    text = fold(f"{item.get('title') or ''} {item.get('description') or ''}")
    worst = None
    for group in (cfg.get("reputation") or {}).values():
        for place in group.get("places", []):
            p = fold(place)
            if any(n == p or re.match(re.escape(p) + r"\s+\d", n) for n in names) or re.search(r"\b(ulic\w*|ul\.)\s+" + re.escape(p) + r"\b", text):
                if worst is None or group["points"] > worst[1]:
                    worst = (place, group["points"])
    return worst


def score(item, cfg):
    """0 to 100, with the reasons, so the page can explain each number.

    Each reason is (label, points won, points possible, kind). The kind (price, size, layout, place,
    centre, outdoor, furn, owner, fresh, rep) lets the page weigh the reasons by the reader's own priorities.
    """
    b, loc, ex = cfg["budget"], cfg["location"], cfg["extras"]
    parts = []

    total = item["total"]
    top, at_max, cheap = b.get("price_points", 20), b.get("price_points_at_max", 16), b.get("cheap_at", 15000)
    if total <= b["comfortable_max"]:
        # In budget: full points up to cheap_at, sliding down to price_points_at_max at comfortable_max.
        pts = top - (top - at_max) * max(0, total - cheap) / max(1, b["comfortable_max"] - cheap)
    else:
        # Over budget: an immediate drop, then down to nothing at hard_max. Only an exceptional flat survives this.
        over = (total - b["comfortable_max"]) / max(1, b["hard_max"] - b["comfortable_max"])
        pts = b.get("over_budget_points", 14) * (1 - min(1, over))
    parts.append(("price" if total <= b["comfortable_max"] else "over budget", round(pts), top, "price"))

    area = item.get("area") or cfg["flat"]["min_area"]
    f = cfg["flat"]
    size_share = (area - f["min_area"]) / max(1, f["size_full_at"] - f["min_area"])
    parts.append(("size", round(5 + (f["size_points_max"] - 5) * min(1, max(0, size_share))), f["size_points_max"], "size"))

    parts.append(("layout " + (item.get("layout") or "?"), cfg["flat"]["layouts"].get(item.get("layout"), cfg["flat"].get("other_layout_points", 0)), max(cfg["flat"]["layouts"].values()), "layout"))

    where = fold(item.get("district"))
    if any(fold(p) in where for p in loc["preferred"]):
        parts.append(("area pick", loc["preferred_points"], loc["preferred_points"], "place"))
    elif any(fold(p) in where for p in loc["good"]):
        parts.append(("central", loc["good_points"], loc["preferred_points"], "place"))
    elif item.get("lat") and item.get("lon"):
        km = _km(item["lat"], item["lon"], *loc["center"])
        pts = next((p for limit, p in loc["distance_points"] if km <= limit), 0)
        parts.append((f"{km:.1f} km out", pts, loc["preferred_points"], "place"))
    else:
        # No map position and no named district (bazos gives a postcode only):
        # look for the neighbourhood in the advert's own words.
        text = fold(f"{item.get('title') or ''} {item.get('description') or ''}")
        if any(place_pattern(p).search(text) for p in loc["preferred"]):
            parts.append(("area pick (from text)", loc["preferred_points"], loc["preferred_points"], "place"))
        elif any(place_pattern(p).search(text) for p in loc["good"]):
            parts.append(("central (from text)", loc["good_points"], loc["preferred_points"], "place"))
        else:
            parts.append(("location ?", 4, loc["preferred_points"], "place"))

    if item.get("garden"):
        parts.append(("garden", ex["garden"], ex["garden"], "outdoor"))
    elif item.get("outdoor"):
        parts.append(("balcony", ex["outdoor"], ex["garden"], "outdoor"))
    else:
        parts.append(("no balcony or garden", 0, ex["garden"], "outdoor"))

    bare = ex.get("unfurnished", 0)
    if bare:
        got = {"no": bare, "part": ex.get("part_furnished", 0)}.get(item.get("furnished"), 0)
        parts.append(({"no": "unfurnished", "part": "partly furnished", "yes": "furnished"}.get(item.get("furnished"), "furnishing not stated"), got, bare, "furn"))

    if item.get("private"):
        parts.append(("no agency", ex["private_owner"], ex["private_owner"], "owner"))
    else:
        parts.append(("agency", 0, ex["private_owner"], "owner"))

    # A little extra the nearer the flat is to the very centre, on top of the neighbourhood points.
    near = loc.get("centre_points", 0)
    if near and item.get("lat") and item.get("lon"):
        km = _km(item["lat"], item["lon"], *loc["center"])
        parts.append((f"{km:.1f} km to centre", round(near * max(0, 1 - km / loc["centre_zero_km"])), near, "centre"))
    elif near:
        parts.append(("not on the map", 0, near, "centre"))

    fresh = cfg.get("freshness") or {}
    if fresh and item.get("days") is not None:
        # A flat on offer for weeks has usually been passed over, or is already promised.
        span = max(1, fresh["zero_at_days"] - fresh["full_until_days"])
        share = min(1, max(0, (fresh["zero_at_days"] - item["days"]) / span))
        label = "1 day on offer" if item["days"] == 1 else f"{item['days']} days on offer"
        parts.append((label, round(fresh["points"] * share), fresh["points"], "fresh"))
    elif fresh:
        parts.append(("advert date unknown", 0, fresh["points"], "fresh"))

    hit = reputation(item, cfg)
    if hit:
        parts.append((f"{hit[0]}: poor reputation", -hit[1], 0, "rep"))

    roof = item.get("roof") or under_roof(f"{item.get('title') or ''} {item.get('description') or ''}")
    if roof == "roof" and ex.get("under_roof"):
        parts.append(("under the roof", -ex["under_roof"], 0, "roof"))
    elif roof == "top" and ex.get("top_floor"):
        parts.append(("top floor: may be under the roof", -ex["top_floor"], 0, "roof"))

    raw = max(0, sum(p[1] for p in parts))
    max_raw = near + fresh.get("points", 0) + b.get("price_points", 20) + cfg["flat"]["size_points_max"] + max(cfg["flat"]["layouts"].values()) + loc["preferred_points"] + ex["garden"] + ex["private_owner"] + ex.get("unfurnished", 0)
    return round(100 * raw / max_raw), parts


def set_age(item, today=None):
    """listed = the day the advert went up, days = how long it has been on offer.

    Where the site does not give the date (bezrealitky), the day we first saw it
    stands in, and listed_known says so: the advert is then at least that old.
    """
    seen = (item.get("first_seen") or "")[:10]
    item["listed_known"] = bool(item.get("published") or item.get("earliest_copy"))
    # published_by: realitysvepomocne shows no dates, but its adverts are numbered in order ("placed no later than")
    item["listed"] = min(filter(None, [item.get("published"), item.get("earliest_copy"), item.get("published_by"), seen]), default=None)
    item["days"] = max(0, ((today or date.today()) - date.fromisoformat(item["listed"])).days) if item["listed"] else None


def evaluate(item, cfg, today=None):
    set_age(item, today)
    # An advert that itself says a fee is due ("Provize RK: 1 nájem", "Provize: Ano") is let through an agency,
    # whatever the site's own owner flag says: no owner points, no owner-only alert, hidden with the agencies.
    if item.get("agency_fee_said") and not item.get("agency_fee_none") and item.get("private") is not False:
        item["private"] = False
    item["total"], guess = total_cost(item, cfg)
    item["fees_estimated"], item["fees_guess"] = bool(guess), guess
    item["reject"] = reject_reason(item, cfg)
    if item.get("furnished") is None:
        # Sites without a field of their own, and adverts stored before this was read.
        item["furnished"] = furnishing(f"{item.get('title') or ''} {item.get('description') or ''}")
    if item["reject"]:
        item["score"], item["score_parts"] = 0, []
    else:
        item["score"], item["score_parts"] = score(item, cfg)
    return item


def alertable(item, cfg, min_score):
    """Worth a WhatsApp message: good enough, private, and over budget only if great."""
    if item.get("reject") or item.get("private") is False:
        return False
    if item["score"] < min_score:
        return False
    if item["total"] > cfg["budget"]["comfortable_max"]:
        return item["score"] >= cfg["budget"]["over_budget_min_score"]
    return True


SOURCE_RANK = {"bezrealitky": 0, "ulovdomov": 1, "sreality": 2, "idnes": 3, "bazos": 4, "svepomocne": 5, "flatio": 6}


# Two sites rarely put the same flat on the same spot of the map, but they stay within a few streets.
SAME_PLACE_KM = 0.75
CLOSE_KM = 0.3
SAME_SITE_KM = 0.1


def _place_stems(item):
    """Street and neighbourhood names of a listing, cut down so they match in any Czech case."""
    out = set()
    for token in re.split(r",| - ", fold(item.get("district"))):
        words = [w for w in re.findall(r"[a-z]+", token)]
        if not words or words[0] == "brno":
            continue
        stem = re.sub(r"[aeiouy]+$", "", max(words, key=len))
        if len(stem) >= 5:
            out.add(stem)
    return out


def _words(item):
    return fold(f"{item.get('title') or ''} {item.get('description') or ''} {item.get('district') or ''}")


def same_flat(a, b):
    """Same layout and rent is already given. Is it also the same place?

    Plenty of different flats share a round rent and a size, so that alone is not
    enough: hiding a real flat as a "duplicate" is worse than showing one twice.
    """
    if abs(a["area"] - b["area"]) > 2:
        return False
    if a.get("lat") and a.get("lon") and b.get("lat") and b.get("lon") and not a.get("approx") and not b.get("approx"):
        km = _km(a["lat"], a["lon"], b["lat"], b["lon"])
        if a.get("source") == b.get("source"):
            return km <= SAME_SITE_KM      # one site puts one flat on one spot
        if km <= CLOSE_KM:
            return True
        # Further apart (sites blur positions differently): only when they also name the same street or area.
        return km <= SAME_PLACE_KM and bool(_place_stems(a) & _place_stems(b))
    # One of them has no map position (bazos): the other one's street or
    # neighbourhood has to be named in its text.
    sa, sb = _place_stems(a), _place_stems(b)
    if sa or sb:
        return any(s in _words(b) for s in sa) or any(s in _words(a) for s in sb)
    return fold(a.get("title")) == fold(b.get("title")) or (
        bool(a.get("description")) and (a["description"][:100] == (b.get("description") or "")[:100])
    )


def mark_duplicates(listings):
    """The same flat is often posted on several sites. Keep one, list the others.

    Same layout, same rent, about the same area and the same place is treated as one
    flat. The kept copy is the private one if any, then the site with the best data.
    """
    groups = {}
    for it in listings:
        if it.get("reject") or not it.get("active") or not it.get("area"):
            continue
        # A house often states its layout on one site and not on another: houses are matched by rent and place alone.
        groups.setdefault(("house" if it.get("kind") == "house" else it["layout"], it["rent"]), []).append(it)
    for candidates in groups.values():
        # Link every pair that is the same flat, then treat each linked set as one.
        sets = []
        for it in candidates:
            hits = [s for s in sets if any(same_flat(it, other) for other in s)]
            merged = [it] + [x for s in hits for x in s]
            sets = [s for s in sets if s not in hits] + [merged]
        for group in sets:
            if len(group) < 2:
                continue
            group.sort(key=lambda r: (not r.get("private"), SOURCE_RANK.get(r["source"], 9), r["first_seen"]))
            keep = group[0]
            keep["also_on"] = [{"source": r["source"], "url": r["url"]} for r in group[1:]]
            keep["first_seen"] = min(r["first_seen"] for r in group)
            # On offer since its earliest advert, whichever site that was on.
            known = [r["published"] for r in group if r.get("published")]
            if known:
                keep["earliest_copy"] = min(known)
            for r in group[1:]:
                r["reject"], r["score"], r["dup_of"] = "duplicate", 0, keep["id"]
