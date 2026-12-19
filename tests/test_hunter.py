import os
import sys
import tempfile
import tomllib
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from hunter import store  # noqa: E402
from hunter.score import alertable, evaluate, mark_duplicates  # noqa: E402
from hunter.text import looks_like_agency, outdoor_flags, parse_area, parse_fees, parse_layout  # noqa: E402

with open(os.path.join(ROOT, "config.toml"), "rb") as f:
    CFG = tomllib.load(f)


def flat(**kw):
    base = dict(id="x:1", source="x", url="u", rent=20000, fees=4000, fees_known=True, area=60,
                layout="2+1", district="Veveří", private=True, outdoor=False, garden=False)
    base.update(kw)
    return evaluate(base, CFG)


class TextTest(unittest.TestCase):
    def test_fees(self):
        self.assertEqual(parse_fees("+ poplatky 4 500 Kč"), (4500, True))
        self.assertEqual(parse_fees("služby 2 500 Kč, zálohy na energie 1 500 Kč"), (4000, True))
        self.assertEqual(parse_fees("cena včetně všech poplatků"), (0, True))
        self.assertEqual(parse_fees("vratná kauce 40 000 Kč"), (None, False))

    def test_layout_area(self):
        self.assertEqual(parse_layout("Pronájem bytu 2+KK Brno"), "2+kk")
        self.assertEqual(parse_area("byt 3+1, 75 m²"), 75.0)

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
        big = flat(rent=21000, fees=4000, area=70, layout="2+kk")
        small = flat(rent=17000, fees=4000, area=55, layout="2+kk")
        self.assertGreater(big["score"], small["score"] + 5)

    def test_over_budget_needs_a_great_flat(self):
        ok = flat(rent=22000, fees=4000, garden=True, area=85)
        meh = flat(rent=22500, fees=4000, district="Bystrc", area=52, layout="2+kk")
        self.assertTrue(alertable(ok, CFG, 55))
        self.assertFalse(alertable(meh, CFG, 0))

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


if __name__ == "__main__":
    unittest.main()
