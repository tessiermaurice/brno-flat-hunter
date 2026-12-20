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
from hunter.text import looks_like_agency, outdoor_flags, parse_area, parse_fees, parse_layout  # noqa: E402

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
    def test_fees(self):
        self.assertEqual(parse_fees("+ poplatky 4 500 Kč"), (4500, True))
        self.assertEqual(parse_fees("služby 2 500 Kč, zálohy na energie 1 500 Kč"), (4000, True))
        self.assertEqual(parse_fees("cena včetně všech poplatků"), (0, True))
        self.assertEqual(parse_fees("vratná kauce 40 000 Kč"), (None, False))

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
        self.assertIsNotNone(flat(layout="1+kk")["reject"])
        self.assertIsNotNone(flat(area=45)["reject"])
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
        self.assertIn(["area pick (from text)", 20, 20], [list(p) for p in named["score_parts"]])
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
        self.assertFalse(run.digest_due(CFG, {}, self.utc(2026, 12, 20, 5, 37)))            # 06:37 Prague
        self.assertTrue(run.digest_due(CFG, {}, self.utc(2026, 12, 20, 6, 7)))              # 07:07 Prague
        sent = {"last_digest": "2026-12-20T06:08:00+00:00"}
        self.assertFalse(run.digest_due(CFG, sent, self.utc(2026, 12, 20, 11, 56)))
        self.assertTrue(run.digest_due(CFG, sent, self.utc(2026, 12, 21, 11, 56)))          # run came hours late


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
        self.assertFalse(u._worth_checking({**old, "area": 30}, CFG, day))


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
        self.assertFalse(u._worth_checking({**old, "layout": "1+kk"}, CFG, date(2026, 12, 20)))
        self.assertFalse(u._worth_checking({**old, "published": None}, CFG, date(2026, 12, 20)))

    def test_a_good_detail_read_clears_an_earlier_failure(self):
        from hunter import store
        db = {"listings": {}, "runs": []}
        first = {"id": "bazos:1", "source": "bazos", "rent": 15000, "detail_error": "timeout", "detail_keys": ["detail_error"]}
        again = {"id": "bazos:1", "source": "bazos", "rent": 15000, "area": 60, "parser": 2, "detail_keys": ["area", "parser"]}
        store.merge(db, [first], {"bazos"})
        store.merge(db, [again], {"bazos"})
        self.assertNotIn("detail_error", db["listings"]["bazos:1"])


if __name__ == "__main__":
    unittest.main()
