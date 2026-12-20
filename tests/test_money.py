"""What a flat costs each month, and how the page shows it.

The advert's wording decides what is added to the rent: the fees it states, and an estimate for energy
it leaves on the tenant's own contract. The page then shows every line, so the total can be checked.
"""
import json
import os
import re
import sys
import tempfile
import tomllib
import unittest
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

import run  # noqa: E402
from hunter import fees, page  # noqa: E402
from hunter.score import SOURCE_RANK, evaluate, total_cost  # noqa: E402
from hunter.sources import bezrealitky  # noqa: E402

with open(os.path.join(ROOT, "config.toml"), "rb") as f:
    CFG = tomllib.load(f)

# Fixed numbers, so the sums below stay readable whatever config.toml is tuned to.
EST = {"fee_estimate": {"base": 1500, "per_m2": 40, "energy_base": 1000, "energy_per_m2": 30,
                        "electricity_base": 600, "electricity_per_m2": 10},
       "flat": {"min_area": 50}}


def cost(**kw):
    item = dict(rent=22000, area=114, fees=1000, fees_known=True)
    item.update(kw)
    return total_cost(item, EST)


class TotalCostTest(unittest.TestCase):
    def test_the_flat_that_started_it(self):
        # Smetanova, 114 m2, rent 22 000, "+ zálohy na služby 1000 Kč a přepis elektřiny a plynu na nájemce".
        # The page said 23 000 all in. Electricity and gas for 114 m2 come on top: 1 000 + 30 x 114 = 4 420.
        read = fees.read(notes=["+ zálohy na služby 1000 Kč a přepis elektřiny a plynu na nájemce"], rent=22000)
        self.assertEqual(cost(**read), (27420, 4420))

    def test_each_kind_of_energy_left_on_top(self):
        self.assertEqual(cost(), (23000, 0))                                   # nothing said: the advert's figure stands
        self.assertEqual(cost(energy_extra="electricity"), (24740, 1740))      # 600 + 10 x 114
        self.assertEqual(cost(energy_extra="gas"), (25680, 2680))              # the rest of the 4 420
        self.assertEqual(cost(energy_extra="energy"), (27420, 4420))
        self.assertEqual(cost(energy_extra="heating"), (27420, 4420))          # electricity that also heats costs like both

    def test_an_unclear_advert_is_judged_by_the_size_of_its_fees(self):
        # usual all-in fees for 114 m2: 1 500 + 40 x 114 = 6 060
        self.assertEqual(cost(fees=8000, energy_extra="energy", energy_unsure=True), (30000, 0))     # high enough to hold the energy
        self.assertEqual(cost(fees=2000, energy_extra="energy", energy_unsure=True), (28420, 4420))  # too low to hold it
        self.assertEqual(cost(fees=8000, energy_extra="energy"), (34420, 4420))                      # said plainly: added whatever the fees

    def test_fees_the_advert_does_not_give_are_estimated_whole(self):
        self.assertEqual(cost(fees=None, fees_known=False), (28060, 6060))
        self.assertEqual(cost(fees=None, fees_known=False, energy_extra="energy"), (28060, 6060))    # one estimate, not two
        self.assertEqual(cost(fees=None, fees_known=False, area=None), (25500, 3500))                # no size either: the smallest flat looked for

    def test_a_headline_price_that_already_holds_the_fees(self):
        # advertised at 25 794; the text says rent 22 000 + fees 3 794, and electricity on the tenant's own contract
        total, guess = cost(rent=25794, fees=3794, rent_in_text=22000, energy_extra="electricity", area=55.85)
        self.assertEqual((total, guess), (25794 + 1158, 1158))
        self.assertEqual(cost(rent=25794, fees=3794, rent_in_text=24000, area=55.85), (29588, 0))    # the text's rent does not explain it

    def test_evaluate_says_what_was_estimated(self):
        base = dict(id="x:1", source="x", url="u", rent=22000, area=114, layout="2+1", district="Veveří", private=True,
                    outdoor=False, garden=False, lat=49.2, lon=16.6, published="2026-12-20")
        said = evaluate(dict(base, fees=1000, fees_known=True, energy_extra="energy"), CFG, date(2026, 12, 20))
        self.assertTrue(said["fees_estimated"])
        self.assertEqual(said["total"], 22000 + 1000 + said["fees_guess"])
        plain = evaluate(dict(base, fees=4000, fees_known=True), CFG, date(2026, 12, 20))
        self.assertEqual((plain["fees_estimated"], plain["fees_guess"], plain["total"]), (False, 0, 26000))


class BezrealitkyFeesTest(unittest.TestCase):
    def read(self, **ad):
        return bezrealitky.read_advert({"price": 20000, "description": "Byt.", **ad})

    def test_the_sites_figure_and_what_it_covers(self):
        got = self.read(charges=4800, serviceCharges=3600, utilityCharges=1200, utilityChargesNote="elektřina",
                        serviceChargesNote="topení, teplá a studená voda, výtahy, úklid")
        self.assertEqual((got["fees"], got["energy_in"], got["energy_extra"]), (4800, True, None))
        self.assertEqual(got["fees_note"], "elektřina · topení, teplá a studená voda, výtahy, úklid")

    def test_a_service_charge_given_per_person(self):
        got = self.read(charges=2800, serviceCharges=300, utilityCharges=2500, serviceChargesNote="300.- Kč/ osobu")
        self.assertEqual((got["fees"], got["fees_people"]), (2800 + 300 * (fees.PEOPLE - 1), fees.PEOPLE))
        got = self.read(charges=5800, serviceCharges=5800, utilityCharges=0, serviceChargesNote="za 2 osoby")
        self.assertEqual((got["fees"], got["fees_people"]), (5800, 2))

    def test_empty_fields_fall_back_to_the_text(self):
        got = self.read(charges=0, description="Nájemné 20 000 Kč + zálohy na služby 3 000 Kč, elektřina se přepisuje na nájemce.")
        self.assertEqual((got["fees"], got["fees_known"], got["energy_extra"]), (3000, True, "electricity"))
        self.assertNotIn("fees", self.read(charges=0))        # nothing anywhere: the list's "not filled in" stands


class PageTest(unittest.TestCase):
    def build(self, *items):
        state = {"listings": {it["id"]: it for it in items}, "runs": [{"at": "2026-12-20T16:00:00+00:00"}]}
        with tempfile.TemporaryDirectory() as d:
            with open(page.build(state, out=os.path.join(d, "index.html"), cfg=CFG), encoding="utf-8") as f:
                html = f.read()
        rows = json.loads(re.search(r"const DATA = (.*);\nconst OPT = ", html).group(1))
        opts = json.loads(re.search(r"const OPT = (.*);\n", html).group(1))
        return html, rows, opts

    def flat(self, **kw):
        base = dict(id="sreality:1", source="sreality", url="https://example.test/1", rent=22000, fees=1000, fees_known=True, area=114,
                    layout="2+1", district="Veveří", private=True, outdoor=False, garden=False, lat=49.2, lon=16.6,
                    published="2026-12-20", active=True, first_seen="2026-12-20T10:00:00+00:00")
        base.update(kw)
        return evaluate(base, CFG, date(2026, 12, 20))

    def test_every_flat_carries_its_price_breakdown(self):
        note = "+ zálohy na služby 1000 Kč a přepis elektřiny a plynu na nájemce"
        html, rows, opts = self.build(self.flat(energy_extra="energy", fees_note=note, description="Dlouhý popis bytu."))
        row = rows[0]
        self.assertEqual(row["rent"] + row["fees"] + row["fees_guess"], row["total"])      # the lines the page shows add up
        self.assertEqual((row["energy_extra"], row["fees_note"], row["fees_estimated"]), ("energy", note, True))
        self.assertNotIn("description", row)                 # the advert's own text stays on the advert's site
        self.assertNotIn("Dlouhý popis", html)
        self.assertEqual(opts["est"], CFG["fee_estimate"])   # the page explains its estimate with the numbers the scoring used
        self.assertEqual(opts["people"], CFG["household"]["people"])
        self.assertNotIn("__DATA__", html)
        self.assertNotIn("__OPTS__", html)

    def test_advert_text_cannot_break_out_of_the_page(self):
        nasty = 'záloha 3 000 Kč </script><script>alert(1)</script><!-- __OPTS__'
        html, rows, opts = self.build(self.flat(fees_quote=nasty, title="a __DATA__ b"))
        self.assertEqual(rows[0]["fees_quote"], nasty)       # the text arrives whole ...
        self.assertNotIn("<script>alert(1)", html)           # ... but never as markup
        self.assertEqual(html.count("</script>"), 2)         # the map library's tag and the page's own script
        self.assertIn("center", opts)                        # and the settings were still filled in where they belong

    def test_flats_that_are_out_stay_out(self):
        rejected = self.flat(id="sreality:3")
        rejected["reject"] = "rented room by room"           # set after scoring, which decides it afresh
        _, rows, _ = self.build(self.flat(), self.flat(id="sreality:2", dead=True), rejected, self.flat(id="sreality:4", active=False))
        self.assertEqual([r["id"] for r in rows], ["sreality:1", "sreality:4"])            # on offer first, then the ones taken down

    def test_every_site_the_bot_reads_has_a_name_a_letter_and_a_rank(self):
        letters = [letter for _, letter in page.SITES.values()]
        self.assertEqual(len(letters), len(set(letters)))    # two sites sharing a letter could share a flat ID
        for name in run.SOURCES:
            self.assertIn(name, page.SITES, name)
            self.assertIn(name, SOURCE_RANK, name)
            self.assertFalse(page.flat_code(f"{name}:1").startswith("X-"), name)


if __name__ == "__main__":
    unittest.main()
