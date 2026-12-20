import math
import re
from datetime import date

from .text import fold, furnishing, place_pattern


def total_cost(item, cfg):
    """Rent + fees, estimating the fees when the listing does not state them."""
    rent = item.get("rent") or 0
    if item.get("fees_known") and item.get("fees") is not None:
        return rent + int(item["fees"]), False
    est = cfg["fee_estimate"]
    area = item.get("area") or cfg["flat"]["min_area"]
    return rent + int(est["base"] + est["per_m2"] * area), True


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
    if item.get("layout") not in cfg["flat"]["layouts"]:
        return f"layout {item.get('layout') or '?'}"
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


def score(item, cfg):
    """0 to 100, with the reasons, so the page can explain each number.

    Each reason is (label, points won, points possible).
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
    parts.append(("price" if total <= b["comfortable_max"] else "over budget", round(pts), top))

    area = item.get("area") or cfg["flat"]["min_area"]
    f = cfg["flat"]
    size_share = (area - f["min_area"]) / max(1, f["size_full_at"] - f["min_area"])
    parts.append(("size", round(5 + (f["size_points_max"] - 5) * min(1, max(0, size_share))), f["size_points_max"]))

    parts.append(("layout", cfg["flat"]["layouts"].get(item.get("layout"), 0), max(cfg["flat"]["layouts"].values())))

    where = fold(item.get("district"))
    if any(fold(p) in where for p in loc["preferred"]):
        parts.append(("area pick", loc["preferred_points"], loc["preferred_points"]))
    elif any(fold(p) in where for p in loc["good"]):
        parts.append(("central", loc["good_points"], loc["preferred_points"]))
    elif item.get("lat") and item.get("lon"):
        km = _km(item["lat"], item["lon"], *loc["center"])
        pts = next((p for limit, p in loc["distance_points"] if km <= limit), 0)
        parts.append((f"{km:.1f} km out", pts, loc["preferred_points"]))
    else:
        # No map position and no named district (bazos gives a postcode only):
        # look for the neighbourhood in the advert's own words.
        text = fold(f"{item.get('title') or ''} {item.get('description') or ''}")
        if any(place_pattern(p).search(text) for p in loc["preferred"]):
            parts.append(("area pick (from text)", loc["preferred_points"], loc["preferred_points"]))
        elif any(place_pattern(p).search(text) for p in loc["good"]):
            parts.append(("central (from text)", loc["good_points"], loc["preferred_points"]))
        else:
            parts.append(("location ?", 4, loc["preferred_points"]))

    if item.get("garden"):
        parts.append(("garden", ex["garden"], ex["garden"]))
    elif item.get("outdoor"):
        parts.append(("balcony", ex["outdoor"], ex["garden"]))
    else:
        parts.append(("no balcony or garden", 0, ex["garden"]))

    bare = ex.get("unfurnished", 0)
    if bare:
        got = {"no": bare, "part": ex.get("part_furnished", 0)}.get(item.get("furnished"), 0)
        parts.append(({"no": "unfurnished", "part": "partly furnished", "yes": "furnished"}.get(item.get("furnished"), "furnishing not stated"), got, bare))

    if item.get("private"):
        parts.append(("no agency", ex["private_owner"], ex["private_owner"]))
    else:
        parts.append(("agency", 0, ex["private_owner"]))

    # A little extra the nearer the flat is to the very centre, on top of the neighbourhood points.
    near = loc.get("centre_points", 0)
    if near and item.get("lat") and item.get("lon"):
        km = _km(item["lat"], item["lon"], *loc["center"])
        parts.append((f"{km:.1f} km to centre", round(near * max(0, 1 - km / loc["centre_zero_km"])), near))
    elif near:
        parts.append(("not on the map", 0, near))

    fresh = cfg.get("freshness") or {}
    if fresh and item.get("days") is not None:
        # A flat on offer for weeks has usually been passed over, or is already promised.
        span = max(1, fresh["zero_at_days"] - fresh["full_until_days"])
        share = min(1, max(0, (fresh["zero_at_days"] - item["days"]) / span))
        label = "1 day on offer" if item["days"] == 1 else f"{item['days']} days on offer"
        parts.append((label, round(fresh["points"] * share), fresh["points"]))
    elif fresh:
        parts.append(("advert date unknown", 0, fresh["points"]))

    raw = sum(p[1] for p in parts)
    max_raw = near + fresh.get("points", 0) + b.get("price_points", 20) + cfg["flat"]["size_points_max"] + max(cfg["flat"]["layouts"].values()) + loc["preferred_points"] + ex["garden"] + ex["private_owner"] + ex.get("unfurnished", 0)
    return round(100 * raw / max_raw), parts


def set_age(item, today=None):
    """listed = the day the advert went up, days = how long it has been on offer.

    Where the site does not give the date (bezrealitky), the day we first saw it
    stands in, and listed_known says so: the advert is then at least that old.
    """
    seen = (item.get("first_seen") or "")[:10]
    item["listed_known"] = bool(item.get("published") or item.get("earliest_copy"))
    item["listed"] = min(filter(None, [item.get("published"), item.get("earliest_copy"), seen]), default=None)
    item["days"] = max(0, ((today or date.today()) - date.fromisoformat(item["listed"])).days) if item["listed"] else None


def evaluate(item, cfg, today=None):
    set_age(item, today)
    item["total"], item["fees_estimated"] = total_cost(item, cfg)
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


SOURCE_RANK = {"bezrealitky": 0, "ulovdomov": 1, "sreality": 2, "bazos": 3}


# Two sites rarely put the same flat on the same spot of the map, but they stay within a few streets.
SAME_PLACE_KM = 0.75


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
    if a.get("lat") and a.get("lon") and b.get("lat") and b.get("lon"):
        return _km(a["lat"], a["lon"], b["lat"], b["lon"]) <= SAME_PLACE_KM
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
        groups.setdefault((it["layout"], it["rent"]), []).append(it)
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
