import unittest

from hunter.agency import read, fee


def crowns(text, rent=18000, private=False, **kw):
    return fee(dict(read(text, **kw), rent=rent, private=private))


class AgencyFeeTest(unittest.TestCase):
    def test_words_from_another_clause_do_not_count(self):
        self.assertEqual(crowns("Byt bez balkonu. Provize RK 15 000 Kč"), (15000, "text"))
        self.assertEqual(crowns("bez zvířat\nProvize RK: 20 000 Kč"), (20000, "text"))
        self.assertEqual(crowns("Nájemník neplatí energie, provize 1 nájem + DPH"), (21800, "text"))
        self.assertEqual(crowns("+ 3 000 Kč, bez poplatků, + provize RK"), (21800, "estimate"))
        self.assertEqual(crowns("provize RK - kauce 36 000 Kč"), (21800, "estimate"))       # the deposit
        self.assertEqual(crowns("Provize RK splatná v roce 2027"), (21800, "estimate"))      # a year
        self.assertEqual(crowns("Provize: 12 100 Kč (10 000 Kč + DPH)"), (12100, "text"))

    def test_rows_and_words_around_the_fee_do_not_count(self):
        # idnes rows run together without their line breaks once read; these must still read the fee row
        self.assertEqual(crowns("Kauce: ve výši jednoho měsíčního nájemného včetně služeb\nProvize RK: ve výši jednoho měsíčního nájemného"), (18000, "text"))
        self.assertEqual(crowns("Cena 18 000 Kč včetně energií a provize RK 1 nájem"), (18000, "text"))
        self.assertEqual(crowns("Byt bez vybavení provize 1 nájem"), (18000, "text"))
        self.assertEqual(crowns("Provize:\nKauce 30 000 Kč"), (21800, "estimate"))          # an empty fee row
        self.assertEqual(crowns("Provize - kauce 30 000 Kč"), (21800, "estimate"))
        self.assertEqual(crowns("provize 1 500 EUR"), (21800, "estimate"))                  # not crowns
        self.assertEqual(crowns("Provize RK (1 nájem)"), (18000, "text"))
        self.assertEqual(crowns("provize 18 000 Kč (+ DPH)"), (21800, "text"))
        self.assertEqual(crowns("provize 12,5 tis."), (12500, "text"))
        self.assertEqual(crowns("Provize 0,5 nájmu"), (9000, "text"))
        self.assertEqual(crowns("Provizi hradí nájemce"), (21800, "estimate"))

    def test_shares_and_other_ways_of_saying_it(self):
        self.assertEqual(crowns("provize 50 % nájmu"), (9000, "text"))
        self.assertEqual(crowns("Provize: půl nájmu"), (9000, "text"))
        self.assertEqual(crowns("provize 10 % z ročního nájemného"), (21600, "text"))
        self.assertEqual(crowns("Provize 18 tis. Kč"), (18000, "text"))
        self.assertEqual(crowns("provize 1 nájem plus DPH"), (21800, "text"))
        self.assertEqual(crowns("Provize:\n1 nájem"), (18000, "text"))
        self.assertEqual(crowns("Provize realitní kanceláře činí jeden měsíční nájem + DPH"), (21800, "text"))
        for text in ("Pronajímatel hradí provizi", "Provizi platí majitel", "Cena: včetně provize"):
            self.assertEqual(crowns(text), (0, "none"), text)

    def test_a_fee_said_on_a_flat_marked_private_is_still_estimated(self):
        self.assertEqual(crowns("Provize: Ano", private=True), (21800, "estimate"))

    def test_a_figure_in_the_advert(self):
        self.assertEqual(crowns("Kauce: 25 000 Kč Provize RK: 21 000 Kč + 21 % DPH Byt je"), (25400, "text"))
        self.assertEqual(crowns("Kauce je 30.000 Kč. Provize pro RK 20.000 Kč."), (20000, "text"))
        self.assertEqual(crowns("- kauce: 26 400 Kč.\n- provize: 18 200 Kč.\nK dispozici od: 1.2. 2027."), (18200, "text"))
        self.assertEqual(crowns("-provize realitní kanceláře: 25 000 Kč v případě zájmu"), (25000, "text"))
        self.assertEqual(crowns("• Provize RK: 18 634 Kč včetně 21% DPH (základ 15 400 Kč + DPH 3 234 Kč)"), (18600, "text"))

    def test_a_fee_told_in_months_follows_the_rent(self):
        self.assertEqual(crowns("kauce 30.000,-Kč, provize 1 nájem + DPH"), (21800, "text"))
        self.assertEqual(crowns("Provize je 1x nájem + 21% DPH."), (21800, "text"))
        self.assertEqual(crowns("Provize RK: jedna měsíční platba, hradí zájemce"), (18000, "text"))
        self.assertEqual(crowns("nájem 18 000 bez DPH, provize 1 nájem"), (18000, "text"))   # "bez DPH" of the rent is no "bez provize"

    def test_no_fee(self):
        for text in ("kauce 30000. Neplatíte provizi RK. U vážného", "Pronájem bytu 2+1 Haškova (bez provize/bez realitky)",
                     "vratná kauce: dle domluvy (provize RK: 0 Kč)", "Ušetříte 20 000 Kč za provizi pro RK!"):
            self.assertEqual(crowns(text), (0, "none"), text)
        self.assertEqual(crowns("", none=True), (0, "none"))

    def test_a_fee_said_without_a_figure_is_estimated(self):
        for text in ("+ energie (5.000,-), provize RK, kauce 30 000 Kč", "Měsíční poplatky: 0 Kč\nProvize: Ano\n", ""):
            self.assertEqual(crowns(text), (21800, "estimate"), text)    # the usual month's rent + 21 % VAT
        self.assertEqual(crowns("+ kauce + provize\n+ zálohy na služby a energie 3718"), (21800, "estimate"))   # the next line's figure
        self.assertEqual(crowns("Vstupní náklady (kauce, nájem, provize) jsou 65.990,- Kč"), (21800, "estimate"))   # a sum of several
        self.assertEqual(crowns("", private=None), (None, None))         # a site that does not say who lets: no guess
        self.assertEqual(crowns("", private=True), (None, None))

    def test_the_sites_own_figure(self):
        self.assertEqual(crowns("+ provize RK", stated=19260.0), (19300, "site"))
        self.assertEqual(crowns("Provize 0 Kč", stated=19260.0), (0, "none"))   # the advert's "no fee" beats the field


if __name__ == "__main__":
    unittest.main()
