import os
import sys
from datetime import date, datetime, timedelta, timezone
import tempfile
import tomllib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from hunter import store  # noqa: E402
from hunter.score import alertable, evaluate, mark_duplicates, same_flat  # noqa: E402
from hunter.text import looks_like_agency, outdoor_flags, parse_area, parse_layout  # noqa: E402

with open(os.path.join(ROOT, "config.toml"), "rb") as f:
    CFG = tomllib.load(f)


def flat(**kw):
    base = dict(id="x:1", source="x", url="u", rent=20000, fees=4000, fees_known=True, area=60,
                layout="2+1", district="Veveří", private=True, outdoor=False, garden=False,
                lat=49.2040, lon=16.5960, published=TODAY.isoformat())
    base.update(kw)
    return evaluate(base, CFG, TODAY)


TODAY = date(2026, 12, 20)


class TextTest(unittest.TestCase):

    def test_layout_area(self):
        self.assertEqual(parse_layout("Pronájem bytu 2+KK Brno"), "2+kk")
        self.assertEqual(parse_area("byt 3+1, 75 m²"), 75.0)

    def test_half_rooms_and_decimal_areas(self):
        self.assertEqual(parse_layout("slunný byt 3,5+1 v širším centru"), "3+1")
        self.assertEqual(parse_layout("byt 2,5 + 1"), "2+1")
        self.assertEqual(parse_area("byt o velikosti 52,98 m² v přízemí"), 52.98)
        self.assertEqual(parse_area("výměře 67,6 m2 + 7 m2 balkon"), 67.6)

    def test_agency_hints(self):
        self.assertTrue(looks_like_agency("Ev.č. 40150 Nabízíme k pronájmu"))
        self.assertFalse(looks_like_agency("Bez realitky, přímo od majitele"))

    def test_outdoor(self):
        self.assertEqual(outdoor_flags("Balkón 4 m²"), (True, False))
        self.assertEqual(outdoor_flags("předzahrádka"), (False, True))


class ScoreTest(unittest.TestCase):
    def test_fees_are_part_of_the_budget(self):
        self.assertIsNotNone(flat(rent=26000, fees=3000)["reject"])
        self.assertIsNone(flat(rent=23000, fees=4000)["reject"])

    def test_unknown_fees_are_estimated(self):
        it = flat(fees=None, fees_known=False, area=60)
        self.assertTrue(it["fees_estimated"])
        self.assertEqual(it["total"], 20000 + 1500 + 40 * 60)

    def test_filters(self):
        # The search is wide: any layout and small flats are kept; rooms and tiny ones are not.
        self.assertIsNone(flat(layout="1+kk", area=30)["reject"])
        self.assertIsNone(flat(layout=None, title="Pronájem bytu atypické 60 m²")["reject"])
        self.assertIsNotNone(flat(layout=None, title="Pronájem pokoje 18 m²")["reject"])
        self.assertIsNotNone(flat(area=20)["reject"])
        self.assertIsNotNone(flat(title="Pár hledá")["reject"])
        self.assertIsNone(flat(title="Majitel hledá nájemce, byt 2+kk")["reject"])
        for room in ("Pronájem pokoje v bytě 3+1, Brno-Štýřice", "Plně zařízený pokoj v prostorném bytě 3+1", "Volný pokoj pod Petrovem",
                     "Pokoj 20 m2 Brno", "Pronajmu pokoj", "Pronájem studentského pokoje v centru Brna"):
            self.assertEqual(flat(title=room, layout="3+1")["reject"], "room in shared flat", room)
        for ok in ("Pronájem bytu 3+1, 3 pokoje", "byt 2+kk s pokojem", "Pronájem jednopokojového bytu"):
            self.assertIsNone(flat(title=ok)["reject"], ok)
        self.assertIsNone(flat(title="Pronájem bytu 2+1, Brno")["reject"])
        self.assertIsNotNone(flat(rent=5000)["reject"])
        self.assertGreater(flat(layout="2+1")["score"], flat(layout="1+kk")["score"])
        self.assertIsNotNone(flat(city="Šlapanice")["reject"])

    def test_preferences_rank(self):
        plain = flat(district="Bystrc", lat=49.22, lon=16.52)["score"]
        self.assertGreater(flat()["score"], plain)
        self.assertGreater(flat(garden=True)["score"], flat(outdoor=True)["score"])
        self.assertGreater(flat(outdoor=True)["score"], flat()["score"])
        self.assertGreater(flat(layout="2+1")["score"], flat(layout="2+kk")["score"])

    def test_bigger_beats_cheaper(self):
        big = flat(rent=19000, fees=4000, area=85, layout="2+kk")
        small = flat(rent=17000, fees=4000, area=55, layout="2+kk")
        self.assertGreater(big["score"], small["score"] + 5)

    def test_one_crown_over_budget_costs_a_lot(self):
        inside = flat(rent=21000, fees=4000)
        over = flat(rent=21001, fees=4000)
        self.assertGreater(inside["score"], over["score"] + 8)
        self.assertGreater(flat(rent=14000, fees=4000)["score"], inside["score"] + 5)

    def test_over_budget_needs_a_great_flat(self):
        mansion = flat(rent=22000, fees=4000, garden=True, area=120)
        good = flat(rent=22000, fees=4000, garden=True, area=85)
        meh = flat(rent=22500, fees=4000, district="Bystrc", area=52, layout="2+kk")
        self.assertTrue(alertable(mansion, CFG, 55))
        self.assertFalse(alertable(good, CFG, 55))
        self.assertFalse(alertable(meh, CFG, 0))

    def test_bazos_location_is_read_from_the_text(self):
        nowhere = dict(district="Brno 602 00", lat=None, lon=None)
        named = flat(**nowhere, description="na ulici Haasova v Brně-Žabovřeskách")
        central = flat(**nowhere, title="Byt na Černých Polích")
        unknown = flat(**nowhere, description="pěkný byt")
        self.assertIn(["area pick (from text)", 20, 20, "place"], [list(p) for p in named["score_parts"]])
        self.assertGreater(named["score"], central["score"])
        self.assertGreater(central["score"], unknown["score"])

    def test_newer_adverts_score_higher(self):
        old = flat(published=(TODAY - timedelta(days=34)).isoformat())
        week = flat(published=(TODAY - timedelta(days=10)).isoformat())
        self.assertEqual(old["days"], 34)
        self.assertGreater(flat()["score"], week["score"])
        self.assertGreater(week["score"], old["score"])

    def test_age_falls_back_to_first_seen(self):
        it = flat(published=None, first_seen="2026-12-18T09:00:00+00:00")
        self.assertEqual((it["listed"], it["days"], it["listed_known"]), ("2026-12-18", 2, False))

    def test_closer_to_the_centre_scores_a_little_higher(self):
        square = flat(lat=49.1951, lon=16.6078)
        edge = flat(lat=49.2190, lon=16.5700)   # same named district, about 3.8 km out
        self.assertGreater(square["score"], edge["score"])
        self.assertLess(square["score"] - edge["score"], 8)

    def test_agencies_never_alert(self):
        self.assertFalse(alertable(flat(private=False, garden=True), CFG, 0))


class DuplicateTest(unittest.TestCase):
    def test_same_flat_on_two_sites_is_listed_once(self):
        a = flat(id="bazos:1", source="bazos", private=True, first_seen="2026-12-01", active=True)
        b = flat(id="ulovdomov:1", source="ulovdomov", private=True, first_seen="2026-12-03", active=True)
        c = flat(id="sreality:1", source="sreality", private=True, rent=21000, first_seen="2026-12-03", active=True)
        mark_duplicates([a, b, c])
        self.assertIsNone(b["reject"])
        self.assertEqual(a["reject"], "duplicate")
        self.assertEqual(b["first_seen"], "2026-12-01")
        self.assertIsNone(c["reject"])

    def test_kept_copy_counts_from_the_earliest_advert(self):
        a = flat(id="sreality:1", source="sreality", private=False, published="2026-11-16", first_seen="2026-12-19", active=True)
        b = flat(id="ulovdomov:1", source="ulovdomov", private=True, published="2026-12-18", first_seen="2026-12-19", active=True)
        mark_duplicates([a, b])
        evaluate(b, CFG, TODAY)
        self.assertEqual((b["listed"], b["days"]), ("2026-11-16", 34))

    def test_same_rent_and_size_in_another_part_of_town_is_another_flat(self):
        kw = dict(private=True, first_seen="2026-12-01", active=True, rent=20000, area=59)
        a = flat(id="bezrealitky:1", source="bezrealitky", district="Božetěchova, Brno - Královo Pole", lat=49.2265, lon=16.5960, **kw)
        b = flat(id="sreality:1", source="sreality", district="Bystrc, Brno-Bystrc, Wollmanova", lat=49.2250, lon=16.5270, **kw)
        c = flat(id="ulovdomov:1", source="ulovdomov", district="Královo Pole, Božetěchova", lat=49.2262, lon=16.5965, **kw)
        mark_duplicates([a, b, c])
        self.assertIsNone(b["reject"])
        self.assertEqual(c["reject"], "duplicate")

    def test_bazos_copy_needs_the_street_or_neighbourhood_in_its_text(self):
        located = dict(area=95, district="Zábrdovice, Příční", lat=49.2002, lon=16.6159)
        yes = dict(area=95.0, district="Brno 602 00", lat=None, lon=None, description="byt 3,5+1 v širším centru, ulice Příční")
        no = dict(area=95.0, district="Brno 602 00", lat=None, lon=None, description="byt v Bystrci")
        self.assertTrue(same_flat(located, yes))
        self.assertFalse(same_flat(located, no))

    def test_rooms_in_shared_flats_are_out(self):
        self.assertEqual(flat(rent=4800, fees=400)["reject"], "room in shared flat")


class StoreTest(unittest.TestCase):
    def test_merge_keeps_details_and_marks_gone(self):
        state = {"listings": {}, "runs": []}
        a = dict(id="s:1", source="s", rent=20000, fees=3000, detail_keys=["fees"])
        b = dict(id="s:2", source="s", rent=21000)
        self.assertEqual(store.merge(state, [a, b], {"s"}), ["s:1", "s:2"])
        for _ in range(store.GONE_AFTER_MISSES):
            store.merge(state, [dict(id="s:1", source="s", rent=19000)], {"s"})
        self.assertEqual(state["listings"]["s:1"]["fees"], 3000)
        self.assertEqual([p[1] for p in state["listings"]["s:1"]["price_history"]], [20000, 19000])
        self.assertFalse(state["listings"]["s:2"]["active"])

    def test_failed_source_does_not_mark_its_flats_gone(self):
        state = {"listings": {}, "runs": []}
        store.merge(state, [dict(id="s:1", source="s", rent=1)], {"s"})
        for _ in range(5):
            store.merge(state, [], set())
        self.assertTrue(state["listings"]["s:1"]["active"])

    def test_save_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.json")
            store.save({"listings": {"a": {"district": "Žabovřesky"}}}, p)
            self.assertEqual(store.load(p)["listings"]["a"]["district"], "Žabovřesky")


class DigestTimeTest(unittest.TestCase):
    def utc(self, *a):
        return datetime(*a, tzinfo=timezone.utc)

    def test_prague_time_follows_summer_time(self):
        self.assertEqual(store.prague(self.utc(2026, 12, 20, 6, 30)).hour, 7)
        self.assertEqual(store.prague(self.utc(2026, 7, 1, 6, 30)).hour, 8)
        self.assertEqual(store.prague(self.utc(2027, 3, 28, 0, 59)).hour, 1)
        self.assertEqual(store.prague(self.utc(2027, 3, 28, 1, 0)).hour, 3)

    def test_summary_goes_out_once_a_day_even_when_the_run_is_late(self):
        import run
        cfg = {**CFG, "alerts": {**CFG["alerts"], "digest_hour": 7}}  # whatever config.toml says
        self.assertFalse(run.digest_due(cfg, {}, self.utc(2026, 12, 20, 5, 37)))            # 06:37 Prague
        self.assertTrue(run.digest_due(cfg, {}, self.utc(2026, 12, 20, 6, 7)))              # 07:07 Prague
        sent = {"last_digest": "2026-12-20T06:08:00+00:00"}
        self.assertFalse(run.digest_due(cfg, sent, self.utc(2026, 12, 20, 11, 56)))
        self.assertTrue(run.digest_due(cfg, sent, self.utc(2026, 12, 21, 11, 56)))          # run came hours late


class UlovdomovDeadAdvertTest(unittest.TestCase):
    def test_an_advert_whose_page_is_gone_is_dropped(self):
        from hunter.sources import ulovdomov as u
        item = {"id": "ulovdomov:4425546", "url": "https://www.ulovdomov.cz/inzerat/x/4425546"}
        self.assertFalse(u.still_online(item, where=lambda url: "https://livendo.cz/pronajem/byty/2-1/brno?z=ulovdomov&neaktivni=1"))
        self.assertTrue(u.still_online(item, where=lambda url: "https://livendo.cz/i/4425546/x?z=ulovdomov"))

    def test_only_old_adverts_that_could_be_shown_are_checked(self):
        from hunter.sources import ulovdomov as u
        day = date(2026, 12, 20)
        old = {"published": "2023-05-23", "rent": 13900, "layout": "2+1", "area": 72}
        self.assertTrue(u._worth_checking(old, CFG, day))
        self.assertFalse(u._worth_checking({**old, "published": "2026-12-17"}, CFG, day))
        self.assertFalse(u._worth_checking({**old, "area": 20}, CFG, day))


class FurnishingTest(unittest.TestCase):
    def test_words_in_the_advert(self):
        from hunter.text import furnishing
        self.assertEqual(furnishing("Byt je nezařízený, pouze kuchyňská linka."), "no")
        self.assertEqual(furnishing("Pronájem bytu bez nábytku"), "no")
        self.assertEqual(furnishing("Byt je částečně zařízený"), "part")
        self.assertEqual(furnishing("Plně vybavený byt 2+1"), "yes")
        self.assertEqual(furnishing("Vybaveno"), "yes")
        self.assertEqual(furnishing("Nevybaveno"), "no")
        self.assertIsNone(furnishing("Kuchyně je vybavena linkou a troubou."))

    def test_unfurnished_scores_higher_and_is_filled_in_from_the_text(self):
        bare = flat(description="Byt je nezařízený.")
        full = flat(description="Plně zařízený byt.")
        self.assertEqual(bare["furnished"], "no")
        self.assertGreater(bare["score"], full["score"])


class BezrealitkyAdvertPageTest(unittest.TestCase):
    def test_publication_date_and_furnishing_come_from_the_advert_page(self):
        from hunter.sources import bezrealitky as b
        got = b.read_advert({"datePosted": 1797287747, "equipped": "CASTECNE", "description": "Nabízím k pronájmu"})
        self.assertEqual(got["published"], "2026-12-14")
        self.assertEqual(got["furnished"], "part")
        self.assertEqual(b.read_advert({"equipped": "NEVYBAVENY"})["furnished"], "no")
        self.assertEqual(b.read_advert({"equipped": "VYBAVENY"})["furnished"], "yes")


class AuditFollowUpTest(unittest.TestCase):
    def test_reasons_always_add_up_to_the_score(self):
        for kw in ({}, {"lat": None, "lon": None}, {"garden": True}, {"private": False}):
            it = flat(**kw)
            got, most = sum(p[1] for p in it["score_parts"]), sum(p[2] for p in it["score_parts"])
            self.assertEqual(it["score"], round(100 * got / most), kw)

    def test_dead_advert_check_details(self):
        from hunter.sources import ulovdomov as u
        item = {"id": "ulovdomov:77", "url": "x"}
        def broken(url):
            raise OSError("site down")
        self.assertTrue(u.still_online(item, where=broken))
        self.assertFalse(u.still_online(item, where=lambda url: "https://livendo.cz/pronajem/byty/brno"))
        old = {"published": "2023-05-23", "rent": 13900, "layout": "2+1", "area": 72}
        self.assertFalse(u._worth_checking({**old, "rent": 40000}, CFG, date(2026, 12, 20)))
        self.assertTrue(u._worth_checking({**old, "published": None}, CFG, date(2026, 12, 20)))   # no date: checked, to be safe

    def test_a_good_detail_read_clears_an_earlier_failure(self):
        from hunter import store
        db = {"listings": {}, "runs": []}
        first = {"id": "bazos:1", "source": "bazos", "rent": 15000, "detail_error": "timeout", "detail_keys": ["detail_error"]}
        again = {"id": "bazos:1", "source": "bazos", "rent": 15000, "area": 60, "parser": 2, "detail_keys": ["area", "parser"]}
        store.merge(db, [first], {"bazos"})
        store.merge(db, [again], {"bazos"})
        self.assertNotIn("detail_error", db["listings"]["bazos:1"])


class IdnesTest(unittest.TestCase):
    CARD = """"> <article><a href="https://reality.idnes.cz/detail/pronajem/byt/brno-u-leskavy/6b27dd41455b79a3f70bc519/" data-brand="PMRE s.r.o." class="c-products__link">
      <img class="image-preloading" data-src="https://sta-reality2.1gr.cz/x.webp">
      <h2 class="c-products__title"><span class="text-capitalize">pronájem</span> bytu 2+1 62 m²</h2>
      <p class="c-products__info"> U Leskavy, Brno - Starý Lískovec </p>
      <span class="pull-left badges__item badges__item--grey mt-7"> Balkon </span>
      <p class="c-products__price"> <strong>14 490 Kč/měsíc</strong> </p></article>"""
    PAGE = """<dl><dt>Užitná plocha</dt><dd>62 m<sup>2</sup></dd><dt>Vybavení</dt><dd>nezařízený</dd>
      <dt>Podlaží</dt><dd>2. patro (3. NP)</dd><dt>Datum nastěhování</dt><dd>01.01.2027</dd><dt>Balkon</dt><dd>8 m<sup>2</sup></dd>
      <dt>Poznámka k ceně</dt><dd>+ poplatky 3 500 Kč</dd></dl>
      <div class="b-desc pt-10 mt-10"><p>Světlý byt.</p></div><script>map({"lat": 49.1636165, "lng": 16.5685750})</script>"""

    def test_card(self):
        from hunter.sources import idnes
        c = idnes.parse_card(self.CARD)
        self.assertEqual((c["id"], c["rent"], c["layout"], c["area"]), ("idnes:6b27dd41455b79a3f70bc519", 14490, "2+1", 62))
        self.assertEqual(c["district"], "U Leskavy, Brno - Starý Lískovec")
        self.assertFalse(c["private"])
        self.assertTrue(c["outdoor"])
        self.assertIsNone(idnes.parse_card("<div>an advertising tile</div>"))
        self.assertTrue(idnes.parse_card(self.CARD.replace("PMRE s.r.o.", "soukromník"))["private"])   # the site's word for an owner
        self.assertEqual(idnes.read_advert(self.PAGE.replace("2. patro (3. NP)", "přízemí (1. NP)"))["floor"], 0)
        self.assertEqual(idnes.read_advert(self.PAGE.replace("Světlý byt.", "Nájemné: 19 500 Kč / měsíc"))["rent_in_text"], 19500)

    def test_advert_page(self):
        from hunter.sources import idnes
        d = idnes.read_advert(self.PAGE)
        self.assertEqual((d["furnished"], d["floor"], d["available_from"], d["area"]), ("no", 2, "2027-01-01", 62))
        self.assertEqual((d["fees"], d["fees_known"]), (3500, True))
        self.assertAlmostEqual(d["lat"], 49.1636165)
        self.assertTrue(d["outdoor"])


class ReputationTest(unittest.TestCase):
    def test_listed_street_costs_points_and_says_why(self):
        calm, rough = flat(district="Zábrdovice, Jugoslávská"), flat(district="Zábrdovice, Příční")
        self.assertGreater(calm["score"], rough["score"])
        self.assertIn(["Příční: poor reputation", -10, 0, "rep"], [list(p) for p in rough["score_parts"]])

    def test_only_whole_names_match(self):
        from hunter.score import reputation
        self.assertIsNone(reputation({"district": "Staré Brno, Kopečná"}, CFG))          # not the street "Stará"
        self.assertEqual(reputation({"district": "Cejl 45, Brno"}, CFG), ("Cejl", 10))
        self.assertEqual(reputation({"district": "U Leskavy, Brno - Starý Lískovec"}, CFG), ("Starý Lískovec", 4))
        self.assertIsNone(reputation({"district": "Brno 602 00"}, CFG))
        self.assertIsNone(reputation({"district": "Stará osada, Brno"}, CFG))
        self.assertEqual(reputation({"district": "Brno 602 00", "description": "Byt na ulici Příční, blízko centra"}, CFG), ("Příční", 10))
        self.assertIsNone(reputation({"district": "Brno 602 00", "description": "Stará zástavba, příční vítr"}, CFG))


class DeadAdvertStoreTest(unittest.TestCase):
    def test_a_dead_advert_leaves_the_page_at_once_and_is_never_added(self):
        from hunter import store
        db = {"listings": {}, "runs": []}
        store.merge(db, [{"id": "ulovdomov:1", "source": "ulovdomov", "rent": 15000}], {"ulovdomov"})
        self.assertTrue(db["listings"]["ulovdomov:1"]["active"])
        new = store.merge(db, [{"id": "ulovdomov:1", "source": "ulovdomov", "rent": 15000, "dead": True},
                               {"id": "ulovdomov:2", "source": "ulovdomov", "rent": 15000, "dead": True}], {"ulovdomov"})
        self.assertFalse(db["listings"]["ulovdomov:1"]["active"])
        self.assertFalse(db["listings"]["ulovdomov:2"]["active"])   # remembered, so it is not opened on every scan
        self.assertEqual(new, [])
        # Not opened in the next scan: it stays dead. Opened and alive: it comes back.
        store.merge(db, [{"id": "ulovdomov:1", "source": "ulovdomov", "rent": 15000}], {"ulovdomov"})
        self.assertFalse(db["listings"]["ulovdomov:1"]["active"])
        store.merge(db, [{"id": "ulovdomov:1", "source": "ulovdomov", "rent": 15000, "checked": True}], {"ulovdomov"})
        self.assertTrue(db["listings"]["ulovdomov:1"]["active"])
        self.assertNotIn("checked", db["listings"]["ulovdomov:1"])
        self.assertNotIn("dead", db["listings"]["ulovdomov:1"])

    def test_one_link_check_a_day_and_at_once_for_a_new_advert(self):
        from hunter.sources import ulovdomov as u
        self.assertEqual(u._slot(datetime(2026, 12, 20, 4, 7, tzinfo=timezone.utc)), 8)
        self.assertEqual(len({u._slot(datetime(2026, 12, 20, h, m, tzinfo=timezone.utc)) for h in range(4, 22) for m in (7, 37)}), 36)
        self.assertTrue(u.still_online({"id": "ulovdomov:442554", "url": "x"}, where=lambda url: "https://livendo.cz/i/442554/byt"))
        self.assertFalse(u.still_online({"id": "ulovdomov:442554", "url": "x"}, where=lambda url: "https://livendo.cz/i/4425546/byt"))


class ContactTest(unittest.TestCase):
    def test_phone_and_email_from_site_and_text(self):
        from hunter.text import contact
        c = contact(name=" Jana Nová ", company="RK Dům", phones=["+420 602 111 222"], emails=["Jana@rk.cz"],
                    text="Volejte 602111222 nebo 777 888 999, cena 15 000 Kč, plocha 123 456 789 m. Pište na byt@seznam.cz.")
        self.assertEqual(c["name"], "Jana Nová")
        self.assertEqual(c["phones"][:2], ["+420 602 111 222", "+420 777 888 999"])   # the repeat is dropped
        self.assertEqual(c["emails"], ["jana@rk.cz", "byt@seznam.cz"])
        self.assertIsNone(contact(text="Byt 2+1, 55 m2, nájem 15 000 Kč + 3 500 Kč."))
        self.assertIsNone(contact(text="Číslo inzerátu 1234567890, PSČ 602 00"))


class FlatCodeTest(unittest.TestCase):
    def test_short_stable_and_unique(self):
        from hunter.page import flat_code
        a = flat_code("sreality:1005211724")
        self.assertRegex(a, r"^S-[2-9A-HJ-NP-Z]{4}$")
        self.assertEqual(a, flat_code("sreality:1005211724"))            # same on every copy of the page
        taken = set()
        codes = [flat_code(f"bazos:{n}", taken) for n in range(3000)]
        self.assertEqual(len(set(codes)), 3000)                           # a clash gets one more character


class RentedByRoomTest(unittest.TestCase):
    def test_a_flat_let_room_by_room_is_not_a_flat_for_one_tenant(self):
        from hunter.text import rented_by_room
        for t in ("Výše nájemného: * Pokoj č. 1: 12 000 Kč + 2 000 Kč inkaso * Pokoj č. 2: 10 000 Kč",
                  "Byt se pronajímá po pokojích.", "Cena za pokoj 8 500 Kč", "Hledáme spolubydlící do bytu 3+1",
                  "Volný pokoj v bytě 4+1", "8 000 Kč/pokoj"):
            self.assertTrue(rented_by_room(t), t)
        for t in ("Byt 3+1, tři neprůchozí pokoje, každý pokoj má okno.", "Pokoj č. 1 má 18 m2, pokoj č. 2 má 14 m2.",
                  "Pronájem bytu 2+1, obývací pokoj s balkonem, nájem 15 000 Kč", "Pronajmeme pokoje + kuchyň jako celek 3+1",
                  "Byt pronajímáme jako celek, nikoliv pro účely spolubydlení.", "Dispozice se hodí pro pár i dva spolubydlící."):
            self.assertFalse(rented_by_room(t), t)
        self.assertEqual(flat(roommate=True, layout="5+1")["reject"], "room in shared flat")


if __name__ == "__main__":
    unittest.main()


class BazosAddressTest(unittest.TestCase):
    def test_the_street_and_neighbourhood_come_from_the_adverts_own_words(self):
        from hunter.text import address_from_text
        # bazos gives only "Brno 602 00"; the owner writes the address in the title or the text
        self.assertEqual(address_from_text("Pronájem 2+1, ulice Merhautova, Černá Pole, 80 m2, balkon",
                                           "Nabízíme k pronájmu slunný byt 2,5+ 1, Černá Pole, ulice Merhautova (u Dětské nemocnice)"),
                         "Merhautova, Černá Pole")
        self.assertEqual(address_from_text("Pronájem, byty/1+kk, 37 m2, Bratislavská 946/82, 60200 Brno, Zábrdovice"), "Bratislavská, Zábrdovice")
        self.assertEqual(address_from_text("2+kk Brno-Bohunice, ul.Arménská, 50m2"), "Arménská, Bohunice")
        self.assertEqual(address_from_text("Pokoj v Líšni"), "Líšeň")                              # any grammatical case
        self.assertEqual(address_from_text("Byt je na ulici Podbělová. Byt má 2 pokoje."), "Podbělová")
        self.assertIsNone(address_from_text("Krb s komínem, lesní park, výhled."))                 # "komín", "lesní" are words, not places
        for text in ("Lesní park je hned za domem.", "Komín v obývacím pokoji je funkční.", "Sadová úprava kolem domu.",
                     "Vybavení: Lednice 2/3 nová", "Kontakt: Jan Novák 12/2"):
            self.assertIsNone(address_from_text(text), text)                                       # capitalised only because a sentence starts
        self.assertEqual(address_from_text("Ulice Cejl. Nabízíme byt."), "Cejl")
        self.assertIsNone(address_from_text("Pronájem bytu 1+kk v Brně"))

    def test_the_pin_goes_on_the_street(self):
        from hunter.text import street_spot
        at = street_spot("Merhautova", near=(49.2034, 16.5986))        # bazos's postcode spot for 602 00
        self.assertAlmostEqual(at[0], 49.2037, places=3)
        self.assertIsNone(street_spot("Merhautova", near=(49.10, 16.40)))   # nowhere near: not trusted
        self.assertAlmostEqual(street_spot("Nádražní")[0], 49.190, places=2)   # Brno's, by the main station, not another town's
        self.assertAlmostEqual(street_spot("Masarykova")[0], 49.192, places=2)  # several towns have one: the one in Brno
        self.assertIsNotNone(street_spot("Kpt. Jaroše"))                        # the map calls it "třída Kpt. Jaroše"
        self.assertIsNone(street_spot("Ulice, která není"))


class UnderTheRoofTest(unittest.TestCase):
    def test_attic_and_top_floor(self):
        from hunter.text import under_roof
        self.assertEqual(under_roof("Podkrovní byt 2+kk se střešními okny"), "roof")
        self.assertEqual(under_roof("Byt v mansardě, šikmé stropy"), "roof")
        self.assertEqual(under_roof("cihlový, 6.patro/6 s výtahem"), "top")              # Příční: top floor only
        self.assertEqual(under_roof("byt v posledním patře domu"), "top")
        self.assertIsNone(under_roof("3. patro/6, výtah"))
        self.assertIsNone(under_roof("Byt není podkrovní, 4.np/5"))
        self.assertIsNone(under_roof("předposlední patro, 1/1 pokoj"))
        for text in ("Byt není v podkroví.", "Mansarda není.", "Byt nemá šikmé stropy.", "bez šikmých stropů", "Nad bytem je ještě podkroví.",
                     "Podkrovní prostory slouží jako sušárna.", "byt není v posledním patře", "4. patro ze 6, poslední patro má terasu", "Byt 1. patro/1"):
            self.assertIsNone(under_roof(text), text)
        self.assertEqual(under_roof("Podlaží: 5/5"), "top")

    def test_points_off(self):
        roof = flat(description="Podkrovní byt se šikmými stropy.")
        top = flat(description="Byt ve 4.NP/4 s výtahem.")
        plain = flat(description="Byt ve 2.NP/4 s výtahem.")
        self.assertIn(("under the roof", -CFG["extras"]["under_roof"], 0, "roof"), [tuple(p) for p in roof["score_parts"]])
        self.assertLess(roof["score"], top["score"])
        self.assertLess(top["score"], plain["score"])


class HouseTest(unittest.TestCase):
    def test_a_house_is_read_with_its_kind_and_layout(self):
        from hunter.sources import sreality
        item = {"hash_id": 1, "advert_name": "Pronájem rodinného domu 4+1 113 m², pozemek 469 m²", "price_czk": 20000,
                "category_main_cb": {"value": 2}, "category_sub_cb": {"value": 37, "name": "Rodinný"},
                "locality": {"city_seo_name": "brno", "citypart_seo_name": "chrlice"}}
        got = sreality._normalise(item, known_ids={"sreality:1"})
        self.assertEqual((got["layout"], got["area"]), ("4+1", 113.0))     # the house, not its garden
        self.assertIn("/pronajem/dum/rodinny/", got["url"])
        self.assertEqual([k for k, _, _ in sreality.KINDS], ["flat", "house"])

    def test_bazos_and_idnes_read_the_house_lists(self):
        from hunter.sources import bazos, idnes
        self.assertTrue(any("/pronajmu/dum/" in u for u in bazos.LISTS))
        self.assertIn("house", dict(idnes.LISTS))
        self.assertTrue(idnes.LINK.search('href="https://reality.idnes.cz/detail/pronajem/dum/brno-jamy/6b21b075328e784162017b24/"'))

    def test_someone_looking_for_a_house_is_out(self):
        from hunter.score import reject_reason
        import run
        cfg = run.load_config()
        wanted = {"rent": 10000, "title": "Dlouhodobý pronájem", "description": "Dobrý den, shánime v Jihomoravském kraji dlouhodobý pronájem domu nebo chalupy s č.p."}
        self.assertEqual(reject_reason(dict(wanted, total=10000), cfg), "someone looking for a flat")
        offer = {"rent": 18000, "total": 21000, "title": "Pronájem domu", "description": "Hledáme spolehlivého nájemníka pro pronájem domu 4+1 v Komíně."}
        self.assertNotEqual(reject_reason(offer, cfg), "someone looking for a flat")
        asked = {"rent": 20000, "total": 23000, "title": "Pronájem bytu 2+kk 58 m²", "description": "Hledáte k pronájmu plně vybavený byt s výbornou dostupností do centra?"}
        self.assertNotEqual(reject_reason(asked, cfg), "someone looking for a flat")


class UlovdomovTailTest(unittest.TestCase):
    OFFER = {"id": 1, "rentalPrice": {"value": 18990}, "priceNote": "+ 4 000 Kč za energie, služby a Internet, + provize RK",
             "description": "Krásný byt.\nZálohy za energie, služby a Internet: 4 000 Kč\n\n - - - - - - - - - -\n\n"
                            "Poznámka k ceně: + 4 000 Kč za energie, služby a Internet, + provize RK\nMěsíční poplatky: 0 Kč\nProvize: Ano\n"}

    def test_the_sites_closing_rows_are_read_once_and_still_mark_the_agency(self):
        from hunter.sources import ulovdomov
        got = ulovdomov._normalise(dict(self.OFFER))
        self.assertEqual(got["fees"], 4000)               # not 8 000: the note and its copy are one payment
        self.assertIs(got["private"], False)              # "+ provize RK" in the cut rows still marks the agency
        self.assertNotIn("Poznámka k ceně", got["description"])

    def test_the_advert_s_own_text_after_a_note_line_is_kept(self):
        from hunter.sources import ulovdomov
        offer = dict(self.OFFER, description="Poznámka k ceně: vše včetně.\nByt má velký balkon a sklep.")
        self.assertIn("balkon", ulovdomov._normalise(offer)["description"])


class NamedFeeTest(unittest.TestCase):
    def test_an_advert_that_names_a_fee_is_an_agency_one(self):
        import run
        from hunter.score import evaluate
        from hunter.agency import read
        item = dict(read("Provize RK: 1 měsíční nájem"), id="bazos:1", source="bazos", title="Pronájem bytu 2+1", rent=18000, fees=3000,
                    fees_known=True, area=60, layout="2+1", private=True, first_seen="2026-12-20T10:00:00+00:00", active=True)
        evaluate(item, run.load_config())
        self.assertIs(item["private"], False)
        self.assertNotIn("no agency", [p[0] for p in item["score_parts"]])


class TwoFlatsOneAdvertTest(unittest.TestCase):
    PAGE = """<h1>Pronájem bytu</h1><div id="property-detail-wrap"><ul>
    <li><strong>Dispozice:</strong><span><span>1+kk</span>, <span>2+kk</span></span></li></ul></div>
    <table><tr><th>Nájemné</th><td>22 000 Kč</td></tr><tr><th>Poplatky</th><td>4 000 Kč</td></tr></table>
    <div id="property-description-wrap"><div class="block-content-wrap"><p>Nabízíme nový byt 1,5+kk (40 m²) s lodžií.
    Měsíční nájem: 22 000 Kč, zálohy 4 000 Kč. Nabízíme také nový byt 1+kk (28 m²) s předzahrádkou (31 m²).
    Měsíční nájem: 18 000 Kč</p></div></div>"""

    def test_only_the_first_flat_is_read(self):
        from hunter.sources import svepomocne
        r = svepomocne.read_advert(self.PAGE, 22000, 4000)
        self.assertEqual(r["area"], 40.0)          # not missing, not the second flat's 28
        self.assertFalse(r.get("garden"))          # the front garden is the other flat's
        self.assertTrue(r["outdoor"])              # the loggia
        self.assertIsNone(r.get("rent_in_text"))   # 18 000 belongs to the other flat
        self.assertTrue(r["several_flats"])


class EmailLinesTest(unittest.TestCase):
    def test_a_flat_shows_size_price_split_agency_and_points(self):
        from hunter import notify
        it = {"id": "sreality:1", "source": "sreality", "url": "https://x", "score": 60, "layout": "2+1", "area": 70,
              "outdoor": True, "furnished": "no", "rent": 17000, "total": 21000, "fees": 4000, "fees_known": True,
              "private": False, "district": "Veveří", "days": 3,
              "score_parts": [["size", 15, 35, "size"], ["agency", 0, 8, "owner"], ["under the roof", -12, 0, "roof"]]}
        text = notify.fmt_item(it, 1)
        for words in ("70 m²", "rent 17 000 + fees and energy 4 000", "Agency, fee not stated: expect about 20 600 Kč",
                      "size 15/35", "under the roof -12", "unfurnished"):
            self.assertIn(words, text)
