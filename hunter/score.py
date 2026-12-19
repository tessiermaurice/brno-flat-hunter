import math

from .text import fold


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
    """0 to 100, with the reasons, so the page can explain each number."""
    b, loc, ex = cfg["budget"], cfg["location"], cfg["extras"]
    parts = []

    total = item["total"]
    if total <= b["comfortable_max"]:
        # Anything in budget is fine: cheaper only nudges the score, size decides.
        pts = 20 - 4 * max(0, total - 15000) / max(1, b["comfortable_max"] - 15000)
    else:
        over = (total - b["comfortable_max"]) / max(1, b["hard_max"] - b["comfortable_max"])
        pts = 14 - 10 * over
    parts.append(("price", round(pts)))

    area = item.get("area") or cfg["flat"]["min_area"]
    f = cfg["flat"]
    size_share = (area - f["min_area"]) / max(1, f["size_full_at"] - f["min_area"])
    parts.append(("size", round(5 + (f["size_points_max"] - 5) * min(1, max(0, size_share)))))

    parts.append(("layout", cfg["flat"]["layouts"].get(item.get("layout"), 0)))

    where = fold(item.get("district"))
    if any(fold(p) in where for p in loc["preferred"]):
        parts.append(("area pick", loc["preferred_points"]))
    elif any(fold(p) in where for p in loc["good"]):
        parts.append(("central", loc["good_points"]))
    elif item.get("lat") and item.get("lon"):
        km = _km(item["lat"], item["lon"], *loc["center"])
        pts = next((p for limit, p in loc["distance_points"] if km <= limit), 0)
        parts.append((f"{km:.1f} km out", pts))
    else:
        parts.append(("location ?", 4))

    if item.get("garden"):
        parts.append(("garden", ex["garden"]))
    elif item.get("outdoor"):
        parts.append(("balcony", ex["outdoor"]))

    if item.get("private"):
        parts.append(("no agency", ex["private_owner"]))

    raw = sum(p for _, p in parts)
    max_raw = 20 + cfg["flat"]["size_points_max"] + max(cfg["flat"]["layouts"].values()) + loc["preferred_points"] + ex["garden"] + ex["private_owner"]
    return round(100 * raw / max_raw), parts


def evaluate(item, cfg):
    item["total"], item["fees_estimated"] = total_cost(item, cfg)
    item["reject"] = reject_reason(item, cfg)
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


def mark_duplicates(listings):
    """The same flat is often posted on several sites. Keep one, list the others.

    Same layout, same rent and about the same area is treated as one flat. The kept
    copy is the private one if any, then the site with the best data.
    """
    groups = {}
    for it in listings:
        if it.get("reject") or not it.get("active") or not it.get("area"):
            continue
        groups.setdefault((it["layout"], it["rent"], round(it["area"] / 3)), []).append(it)
    for group in groups.values():
        if len(group) < 2:
            continue
        group.sort(key=lambda r: (not r.get("private"), SOURCE_RANK.get(r["source"], 9), r["first_seen"]))
        keep = group[0]
        keep["also_on"] = [{"source": r["source"], "url": r["url"]} for r in group[1:]]
        keep["first_seen"] = min(r["first_seen"] for r in group)
        for r in group[1:]:
            r["reject"], r["score"], r["dup_of"] = "duplicate", 0, keep["id"]
