"""How the fee reader understands real advert wording.

Every line below is a price note or a sentence taken from a real advert (Brno, December 2026), with the
monthly figure a careful reader would take from it for a household of two, and what still comes on top
of that figure without an amount ("electricity" or "energy").
"""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from hunter import fees  # noqa: E402

U = "unknown"   # the advert gives no figure: the bot estimates instead

# the site's price note(s), the advert's rent, the monthly fees, what comes on top without a figure
NOTES = [
 (["+ zálohy na služby 1000 Kč a přepis elektřiny a plynu na nájemce"], 22000, 1000, "energy"),
 (["+ 3 000 Kč zálohy na služby a energie + kauce + provize RK"], None, 3000, None),
 (["+ 10 042 Kč záloha na energie a služby + 1 500 Kč za parkovací místo + vratná kauce + provize RK"], None, 10042, None),
 (["+ 1 900 Kč služby domu + 1 000 Kč záloha na elektřinu v jednotce + 31 800 Kč kauce + 22 748 Kč provize RK"], None, 2900, None),
 (["+ 2 420 Kč za služby + energie + 25 000 Kč vratná kauce + administrativní poplatek"], None, 2420, "energy"),
 (["+ 2 420 Kč za služby + 2 000 Kč energie +  25 000 Kč vratná kauce + administrativní poplatek"], None, 4420, None),
 (["+ 3 437,- zálohy na služby, + 1 200,- zálohy na elektřinu, + provize RK+ kauce"], None, 4637, None),
 (["+ 3.600,- zálohy na služby + přepis elektřiny na nájemníky + 1700,- Kč garážové stání + depozit + provize RK"], None, 3600, "electricity"),
 (["+ 600 Kč/os./měsíc za vodu a služby domu + elektřina (cca 1 200 Kč/měsíc) a plyn (cca 1 540 Kč/měsíc) se přepisují na nájemce + vratná kauce + provize"], None, 3940, None),
 (["vratná jistota, náklady na bydlení 3 200 Kč, poplatek za podnájem"], None, 3200, None),
 (["vratná jistota, 3 169 Kč náklady na bydlení, poplatek za podnájem"], None, 3169, None),
 (["vratná kauce + náklady na bydlení 4 600 Kč + poplatek za podnájem"], None, 4600, None),
 (["+ 4200,-Kč služby včetně energií, včetně poplatků, + provize RK, včetně právního servisu"], None, 4200, None),
 (["+ 5 000 Kč včetně energií"], None, 5000, None),
 (["+ energie (3 000 Kč) a služby (2 500 Kč) + provize RK"], None, 5500, None),
 (["+ 5.200 Kč (1os.) a 6.800 Kč (2os.) za služby, včetně provize"], None, 6800, None),
 (["+ zálohy na energie a služby 1.929 Kč/měs. pro 1 osobu, další osoba + 614 Kč/měs., vratná kauce 16.500 Kč, + provize RK"], None, 2543, None),
 (["+ zálohy na energie a služby 3.900 Kč/měs./1 osoba + každá další osoba 760,-Kč/měs.+  vratná kauce 25.000 Kč, + provize RK"], None, 4660, None),
 (["+ inkaso 3 425 Kč pro 2 osoby + elektřina 1 100 Kč + kauce 19 000 Kč + provize RK"], None, 4525, None),
 (["+ služby  5.300,-Kč/2osoby + internet 550,-Kč + 1.500,-Kč 2parkovací místa"], None, 5300, None),
 (["3500,- + 200,-/os voda + 300,- úklid"], None, 4200, None),
 (["Zálohy 3 000 Kč měsíčně za osobu, při třech osobách 9 000 Kč měsíčně., bez poplatků, + provize RK"], None, 6000, None),
 (["+ služby dle počtu osob, 6000 voda a topení, elektřina je převedena na nájemníka"], None, 6000, "electricity"),
 (["+ záloha na služby 3 425 Kč a záloha na el. energie dle počtu osob, včetně DPH, včetně poplatků, + provize RK, včetně právního servisu"], None, 3425, "electricity"),
 (["Uvedená cena je bez energií, které činí 3.000 Kč za měsíc"], None, 3000, None),
 (["17500 Záloha na plyn: 300,- | Záloha na elektřinu: 1 000,- | TUV, vytápění, vodné-stočné, osv: 2 900,-"], 17500, 4200, None),
 (["Nájemné: 15 200 Kč / měsíc Zálohy na služby: 4 000 Kč / měsíc Vratná kauce: 30 400 Kč Provize RK: 18 392 Kč"], 15200, 4000, None),
 (["Zálohy na služby a energie: 3 291 Kč / měsíc (služby SVJ 811 Kč + elektřina 980 Kč + doporučená záloha na plyn 1 500 Kč)"], None, 3291, None),
 (["včetně energií"], None, 0, None),
 (["bez energií"], None, U, None),
 (["+ energie"], None, U, None),
 (["+ inkaso"], None, U, None),
 (["Cena není včetně zálohových plateb"], None, U, None),
 (["cena včetně poplatků"], None, 0, None),
 (["včetně poplatků, + provize RK, včetně právního servisu"], None, 0, None),
 (["bez poplatků, + provize RK"], None, U, None),
 (["+ 2.500 Kč zálohy za služby a energie + vlastní spotřeba elektřiny, + provize RK"], None, 2500, "electricity"),
 (["+ zálohy na služby 2.535 / měsíc, elektřinu si hlásí na své jméno, kauce 30.000,-Kč, provize 1 nájem + DPH"], None, 2535, "electricity"),
 (["+ záloha na vodu a služby 500,-/os.,vrtatná kauce jeden nájem, + energie-elektřina a plyn, které bude mít nájemce napsané na sebe a provize RK."], None, 1000, "energy"),
 (["+ 500,- Kč zálohy na služby/ 1 osoba + přepis elektřiny a plynu na nájemce + depozit + provize RK"], None, 1000, "energy"),
 (["+ vyúčtovatelná záloha na služby a energie 3.700,- Kč + elektřina + internet"], None, 3700, "electricity"),
 (["+ zálohy na služby 5 243,- Kč + elektřina, internet, plyn, které si nájemce převede sám na sebe., včetně DPH, + provize RK"], None, 5243, "energy"),
 (["+ energie 3000-3500,-Kč, + provize RK"], None, 3250, None),
 (["+ energie 5 tis. + vratná kauce 48 000 Kč + provize RK"], None, 5000, None),
 (["+ kauce (15.000,-), + zálohy na služby a energie (3.500,-), + provize RK"], None, 3500, None),
 (["+ provize RK, kauce energie a služby 5000,- Kč"], None, 5000, None),
 (["nájemné 17 000 Kč + kryté parkovací stání 1 500 Kč + energie 3 500 Kč + kauce 28 000 Kč + provize 22 000 Kč + DPH"], 17000, 3500, None),
 (["18 000 Kč +  inkaso 3800,-Kč por 2 os,  další osoba +400,- Kč za vodu"], 18000, 3800, None),
 (["Zálohy za služby 3500 Kč - 1. osoba, každá další osoba + 1200 Kč / osoba"], None, 4700, None),
 (["+ 3 505 Kč/měsíc za energie + služby za osobu, + provize RK"], None, 7010, None),
 (["V ceně je zahrnut internet!  Zálohy na energie a služby 4.000,-Kč pro 1 osobu. Pro dvě osoby 4.500,-Kč."], None, 4500, None),
 (["+ Jistota 12 000,- Kč, + provize RK", "3000"], None, 3000, None),
 (["+ zálohy 3 500 Kč/měsíc, vratná kauce 30 000 Kč. Celkové vstupní náklady (první nájemné, kauce, provize) jsou 65.990,- Kč. Nájemné 14 490 Kč/měsíc + zálohy 3 500 Kč/měsíc. Vratná kauce 30"], 14490, 3500, None),
 (["energie a služby ve výši 3159,-Kč.Celková měsíční platba pro 1-2 nájemce je 17959,-Kč."], 14800, 3159, None),
 (["+ 4.000,- náklady na energie + depozit + provize RK + 4,000,- energy costs + deposit + real estate commission"], None, 4000, None),
 (["+ 2 000 Kč záloha za služby a energie, + 2 500 Kč parkovací stání, + 30 000 Kč vratná kauce, + provize RK"], None, 2000, None),
 (["+ služby 450,- Kč/osoba + přepis energií na nájemníka + depozit + provize RK"], None, 900, "energy"),
 (["Elektřina a plyn se přepisuje na nájemníka. Paušál (náklady pro dům a voda) je ve výši 800,-Kč na osobu."], None, 1600, "energy"),
 (["Nájemné 14 000 Kč/měsíc + inkaso 250 Kč/osoba/měsíc. Elektřina a plyn se přepisují na nájemníka a hradí se samostatně přímo dodavatelům."], 14000, 500, "energy"),
 (["+ inkaso 1500,-Kč + přepis elektřiny na nájemce + provize"], None, 1500, "electricity"),
 (["+ inkaso 4.500 kč/měs (elektřina a voda)"], None, 4500, None),
 (["+ zálohy na služby a energie cca 4800 Kč + garážové stání ( nutná součást bytu) provize RK + vratná kauce"], None, 4800, None),
 (["+ 2.600Kč vyúčtovatelné energie + přepis elektřiny na nájemce"], None, 2600, "electricity"),
 (["zálohy 4.720 Kč, elektřina a plyn se převádí na nájemníka"], None, 4720, "energy"),
 (["služby fixně 4.100,- Kč na měsíc + přepis elektřiny a plynu na nájemníka + vratná kauce + provize RK, + provize RK"], None, 4100, "energy"),
 (["+ zálohy na služby ve výši 2.218 Kč, elektřina a internet se přepisují na nájemce"], None, 2218, "electricity"),
 (["+ 3500 měsíční poplatky včetně zálohy na elektriku + 450 Kč internet"], None, 3500, None),
 (["+ energie dle spotřeby. + provize RK. Kauce.", "4000"], None, 4000, None),
 (["+služby / 1000kč osoba\nElektřina a plyn se přepisuje na nájemníka"], None, 2000, "energy"),
 (["+ Služby včetně elektřiny:  3 000 Kč/měs., + provize RK"], None, 3000, None),
 (["Vyúčtovatelné zálohy na služby včetně elektřiny: 4 000 Kč / měsíc"], None, 4000, None),
 (["cena vč. zálohy na energie, vodu, služby,internet. plus jeden nájem vratná kauce a provize RK"], None, 0, None),
 (["- včetně internetu, energií i služeb pro jednu osobu za lůžko"], None, 0, None),
 (["Cena nájmu včetně paušálních služeb"], None, 0, None),
 (["+ Voda: 300 Kč/měs./osobu., + provize RK"], None, 600, None),
 (["+ záloha na vodu: 300 Kč/osob./měs., + provize RK"], None, 600, None),
 (["5 250 Kč poplatky/2 osoby"], None, 5250, None),
 (["+ zálohy na energie a služby 5.500,-Kč/měsíc (2 osoby)"], None, 5500, None),
 (["+ 3.025,- Kč zálohy na služby (1os.) + přepis elektřiny na nájemníka depozit + provize"], None, 3025, "electricity"),
 (["27000 nájem +3000 služby"], 27000, 3000, None),
 (["+2500+ kauce +provize rk"], None, 2500, None),
 (["+5000"], None, 5000, None),
 (["Měsíční zálohy 3,369 Kč, vratná jistota, poplatek za podnájem."], None, 3369, None),
 (["+ zálohy na služby a DPH, neplatíte provizi za zprostředkování nájmu."], None, U, None),
 (["Detail plateb v textu inzerce"], None, U, None),
 (["+ cena za energie, služby a Internet, + provize RK"], None, U, None),
 (["10 000 Kč za energie, služby a Internet, + provize RK"], None, 10000, None),
 (["+ 4 000 Kč za energie, služby a Internet"], None, 4000, None),
 (["+ 5000 Kč za energie/služby/parkovací místo v domě/Internet + provize kanceláři"], None, 5000, None),
 (["1500 Kč za parkování"], None, U, None),
 (["+ provize 35000 Kč"], None, U, None),
 (["+ kauce 20 000 Kč"], None, U, None),
 (["+ paušál za služby 5200 Kč + parkovací stání 1500 Kč + kauce + provize RK"], None, 5200, None),
 (["+ poplatky 5000 Kč provize 23 000 kč, kauce 30 000 kč"], None, 5000, None),
 (["Provize 24 400 Kč hradí nájemce. Nájem na dobu určitou 1 rok s možností prodloužení. zálohy na energie 4 500 Kč/měs."], None, 4500, None),
 (["služby 250 Kč + záloha na vodu 400 Kč/osoba, elektřina cca 3.000 Kč (přepis smlouvy)"], None, 4050, None),
 (["+  4038 + záloha na el. energii"], None, 4038, "electricity"),
 (["+ 2 420 Kč + DPH paušální služby, + spotřeba energií 2 000 Kč měsíčně, vratná kauce 25 000 Kč. Akční podnájemné platí pro smlouvy uzavřené v prosinci"], None, 4420, None),
 (["+ energie 6 500 Kč (roční vyúčtování dle skutečné spotřeby)", "6 500"], None, 6500, None),
 (["+ záloha na energie a služby 4.000Kč/měsíc, + vyhrazené parkovací místo 1.500Kč/měsíc, + provize RK"], None, 4000, None),
 (["+ zálohy na energie a služby v rámci budovy 900Kč/osoba/měsíc, + vlastní spotřeba el. energie a plynu"], None, 1800, "energy"),
 (["+ 1.000,- Kč záloha na vodu + plyn a elektřina přepis na nájemce + kauce + provize RK"], None, 1000, "energy"),
 (["+ 1.100,- Kč zálohy na služby + přepis el. a plynu na nájemníky + kauce + provize RK"], None, 1100, "energy"),
 (["+ 1533 Kč , zálohy na služby + elektřina a plyn + vratná kauce + provize, + provize RK"], None, 1533, "energy"),
 (["+ 2.300,- Kč elektřina + depozit 27.600,- Kč + provize RK 13.915,- Kč"], None, 2300, None),
 (["+ cca 2 664 Kč zálohy na služby a energie  + elektřina a plyn + vratná kauce + provize"], None, 2664, "energy"),
 (["+ 3 947 Kč/měsíc služby a energie, + 2 000 Kč/měsíc garážové parkovací stání, bez poplatků, + provize RK, včetně právního servisu"], None, 3947, None),
 (["+ 3.800 Kč zálohy na služby + přepis elektřiny na nájemníka + 350 Kč internet + kauce + provize"], None, 3800, "electricity"),
 (["nájemné činí 21.900, služby 3.000 Kč + elektřina a plyn, jistota ve výši jednoho měsíčního nájemného + provize RK ve výši jednoho měsíčního nájemného"], 21900, 3000, "energy"),
 (["+ zálohy na energie a služby, 2x vratná kauce. Cena vč. parkovacího stání, + provize RK"], None, U, None),
 (["+ paušálně elektřina, topení, voda, výměna ložního prádla"], None, U, None),
 (["+ provize RK", "7000 Kč/měs. nebo dle náročnosti spotřeby nájemce a počtu bydlících osob"], None, 7000, None),
 (["+ 5 200 Kč energie + deposit"], None, 5200, None),
 (["- plus energie a služby ve výši 3.000,-Kč měsíčně"], None, 3000, None),
 (["plus 3.400,-Kč energie a služby měsíčně včetně internetu"], None, 3400, None),
 (["+ služby 2184,-Kč + elekřina 1000,-Kč, včetně poplatků, + provize RK, včetně právního servisu"], None, 3184, None),
 (["400,-Kč/osoba/měs. zálohy na služby a 3.000,-Kč měsíčně záloha na inkaso + provize RK"], None, 3800, None),
 (["3 933 Kč zálohové platby, poplatek za podnájem, jistota"], None, 3933, None),
 (["náklady na bydlení odpovídají 4-členné rodině", "4500"], None, 4500, None),
 (["k ceně je potřeba připočítat fixní cenu služeb., včetně DPH, bez poplatků, + provize RK, včetně právního servisu"], None, U, None),
 (["+ zálohy na služby 4.820,- Kč/1osoba + vratná kauce + provize"], None, 4820, None),
 (["+ energie a služby 3000,-Kč/1 os,3700,-Kč/ 2 os.,4400,-Kč/3 os.\nCelková měsíční platba je 20.000,-Kč/1os., 20.700,-Kč/2os, 21.400,-Kč/3os"], 17000, 3700, None),
 (["+ záloha 3.600,- Kč na služby a energie"], None, 3600, None),
 (["+ poplatky 4 500 Kč"], None, 4500, None),
 (["služby 2 500 Kč, zálohy na energie 1 500 Kč"], None, 4000, None),
 (["vratná kauce 40 000 Kč"], None, U, None),
 (["+ provize RK", "5160 Kč"], None, 5160, None),
 (["vratná jistota 21.000,- Kč, náklady na bydlení 6000,- kč, poplatek za podnájem"], None, 6000, None),
 (["+ zálohy na služby a energie 3 489 Kč + parkovací stání 1 800 Kč + provize + kauce", "3489 Kč"], None, 3489, None),
 (["+ zálohy na služby a energie 5 049 Kč + provize + kauce, + provize RK", "zálohy na služby a nergie 5039 (včetně ostrahy , fitness zóny atd.)"], None, 5049, None),
]

# the advert's running text, its rent, the monthly fees, what comes on top without a figure
TEXTS = [
 ("Volný ihned, 2 osoby, ne rodina, bez zvířat, cena 15 900,- + 6 100,- inkaso.", 15900, 6100, None),
 ("Nájemné 14 000 Kč + poplatky 3 500 Kč + kauce 28 000 Kč. Elektřina se převádí na nájemce.", 14000, 3500, "electricity"),
 ("Byt po rekonstrukci, nové rozvody – elektřina, voda, plyn. Volný ihned, samostatné WC.", None, U, None),
 ("Byt má plynový kotel a elektrický bojler. Nájem 15 000 Kč včetně služeb, energie si nájemce hradí sám.", 15000, 0, "energy"),
 ("V okolí je veškerá občanská vybavenost včetně služeb.", None, U, None),
 ("Cena 12 000 Kč + energie.", 12000, U, None),
 ("Měsíční nájem 13 500 Kč + 2 500 Kč zálohy na služby, elektřina a plyn přepisem na nájemce. Kauce 27 000 Kč.", 13500, 2500, "energy"),
 ("K nájmu se platí zálohy na služby a energie ve výši 4 200 Kč.", None, 4200, None),
 ("Rekonstrukce topení 2021, nová okna. Vytápění plynové.", None, U, None),
 ("Byt 2+1 114 m2, tel. 777 123 456, 3. patro, sklep 4 m2.", None, U, None),
 ("Nájemné 16 000 Kč/měs. včetně všech poplatků a energií.", 16000, 0, None),
 ("Cena je bez energií. Kauce 2 nájmy.", None, U, None),
 ("Nájem 11 000 + služby 2 500 + energie (elektřina cca 1 200, plyn 900). Kauce 22 000.", 11000, 4600, None),
 ("Byt je bez plynu, vaření na elektrické desce. Nájemné 12 500 Kč, poplatky 3 000 Kč.", 12500, 3000, None),
 ("Energetická náročnost budovy G, měrná spotřeba energie 250 kWh/m2 za rok.", None, U, None),
 ("Cena: 14 500 Kč + inkaso 4 tis. + kauce.", 14500, 4000, None),
 ("Nájemné 13 000 Kč, služby 2 000 Kč, elektřinu a plyn si nájemce převádí na sebe.", 13000, 2000, "energy"),
]


class RealWordingTest(unittest.TestCase):
    def check(self, got, want, extra, said):
        self.assertEqual(got["fees"] if got["fees_known"] else U, want, said)
        self.assertEqual(got["energy_extra"], extra, said)

    def test_price_notes(self):
        for notes, rent, want, extra in NOTES:
            with self.subTest(note=" | ".join(notes)[:80]):
                self.check(fees.read(notes=notes, rent=rent, people=2), want, extra, notes)

    def test_running_text(self):
        for text, rent, want, extra in TEXTS:
            with self.subTest(text=text[:80]):
                self.check(fees.read(text=text, rent=rent, people=2), want, extra, text)


class FeeReaderTest(unittest.TestCase):
    def test_the_flat_that_started_it(self):
        # Smetanova, 114 m2: the page showed 23 000 Kč "all in" although electricity and gas come on top.
        got = fees.read(notes=["+ zálohy na služby 1000 Kč a přepis elektřiny a plynu na nájemce", ""], rent=22000)
        self.assertEqual((got["fees"], got["fees_known"], got["energy_extra"], got["energy_in"]), (1000, True, "energy", None))

    def test_a_figure_that_holds_energy_says_so(self):
        got = fees.read(notes=["+ 3 000 Kč zálohy na služby a energie + kauce + provize RK"])
        self.assertEqual((got["fees"], got["energy_extra"], got["energy_in"]), (3000, None, True))
        self.assertIsNone(fees.read(notes=["+ zálohy na služby 3 000 Kč"])["energy_in"])     # nothing said either way

    def test_household_size(self):
        note = ["+ zálohy na energie a služby 1.929 Kč/měs. pro 1 osobu, další osoba + 614 Kč/měs."]
        self.assertEqual(fees.read(notes=note, people=1)["fees"], 1929)
        self.assertEqual(fees.read(notes=note, people=3)["fees"], 1929 + 2 * 614)
        self.assertEqual(fees.read(notes=note, people=2)["fees_people"], 2)
        whole_bill = fees.read(notes=["+ zálohy na služby 4.820,- Kč/1osoba"], people=2)
        self.assertEqual((whole_bill["fees"], whole_bill["fees_people"]), (4820, 1))     # for one person: not doubled, and said so
        self.assertIsNone(fees.read(notes=["+ služby 3 000 Kč"], people=2)["fees_people"])   # not charged by the person
        self.assertEqual(fees.read(notes=["+ voda 300 Kč/os."], people=3)["fees"], 900)
        both = ["+ 5.200 Kč (1os.) a 6.800 Kč (2os.) za služby"]
        self.assertEqual([fees.read(notes=both, people=n)["fees"] for n in (1, 2, 3)], [5200, 6800, 6800])

    def test_the_sites_own_figure_comes_first(self):
        # ulovdomov and bezrealitky hold the monthly fees in a field of their own
        got = fees.read(notes=["+ plyn a elektřina přepis na nájemce + kauce"], stated=1000)
        self.assertEqual((got["fees"], got["energy_extra"]), (1000, "energy"))
        got = fees.read(notes=["Elektřina a plyn se přepisují přímo na nájemce."], stated=2600, stated_energy=True)
        self.assertEqual((got["fees"], got["energy_extra"], got["energy_in"]), (2600, None, True))   # the owner gave a figure for energy
        self.assertEqual(fees.read(notes=["elektřina, plyn"], stated=1500, stated_energy=False)["energy_extra"], "energy")
        self.assertIsNone(fees.read(notes=["+ energie"], stated=3000)["energy_extra"])               # the figure may well be that energy

    def test_rent_named_in_the_text(self):
        got = fees.read(text="Nájemné: 19 500 Kč, zálohy na služby: 4 500 Kč.", rent=24000)
        self.assertEqual((got["fees"], got["rent_in_text"]), (4500, 19500))
        self.assertIsNone(fees.read(text="Nájemné 24 000 Kč, zálohy 4 500 Kč.", rent=24000)["rent_in_text"])

    def test_numbers_that_are_not_money(self):
        for text in ("Byt 2+1 114 m2 ve 3. patře, 300 m od zastávky.", "Rekonstrukce elektřiny 2019, plynový kotel z roku 2021.",
                     "Volejte 777 123 456 nebo +420 602 111 222.", "Kauce 30 000 Kč, provize 15 000 Kč."):
            self.assertFalse(fees.read(text=text)["fees_known"], text)

    def test_one_payment_named_twice_is_counted_once(self):
        for text, rent, want in (
            ("Zálohy za vodu, vytápění a elektřinu: 5 000 Kč měsíčně. Průkaz nebyl dodán. Cena: + energie (5.000,-), provize RK", 13200, 5000),
            ("Pronájem. 13 500 Kč/měsíc + 2 500 Kč/měsíc za energie a služby. Volné ihned. Cena: + Inkaso 2.500,- Kč.", 13500, 2500),
            ("Měsíční náklady 4.000 Kč. Cena: další pozn.:+ zálohy na energie ve výši 4.000 Kč/měsíc, + jistota, + provize RK. Elektřina: 230 V", 22000, 4000),
        ):
            got = fees.read(text=text, rent=rent)
            self.assertEqual((got["fees"], got["energy_extra"], got["energy_in"]), (want, None, True), text)
        # two bills that happen to cost the same are two bills
        self.assertEqual(fees.read(notes=["+ elektřina 1 000 Kč + plyn 1 000 Kč"])["fees"], 2000)
        self.assertEqual(fees.read(text="Záloha na elektřinu 1 000 Kč měsíčně. Záloha na plyn 1 000 Kč měsíčně.")["fees"], 2000)

    def test_the_whole_cost_of_living_holds_the_energy(self):
        # ulovdomov 5690087: the note's "+ energie" is the same money the text puts a figure on
        got = fees.read(notes=["+ energie, + provize RK"], rent=15500,
                        text="Byt je volný. Celkové náklady na bydlení jsou: 4.200,- Kč (vyúčtovatelné dle skutečné spotřeby) + internet a TV.")
        self.assertEqual((got["fees"], got["energy_extra"], got["energy_in"]), (4200, None, True))

    def test_a_headline_price_that_already_holds_the_fees(self):
        # bazos 227669163: advertised at 25 794, the text splits it into rent and fees
        text = "Nájemné: 22 000 Kč měsíčně. Zálohy na služby: 3 794 Kč měsíčně. Elektřinu a internet si nájemce přepisuje na sebe."
        got = fees.read(text=text, rent=25794)
        self.assertEqual((got["fees"], got["rent_in_text"], got["energy_extra"]), (3794, 22000, "electricity"))
        # a rent in the text that does not explain the headline is left alone
        self.assertIsNone(fees.read(text="Měsíční nájemné činí 28 000 Kč + 4 000 Kč zálohy na služby.", rent=27000)["rent_in_text"])

    def test_a_price_said_to_include_the_fees(self):
        got = fees.read(text="Pronájem. Cena celkem s inkasem 18 500 Kč.", rent=18500)
        self.assertEqual((got["fees"], got["fees_known"], got["energy_in"]), (0, True, True))

    def test_a_sum_no_flat_costs_is_not_believed(self):
        # beds priced one by one in a shared house add up to nonsense
        text = "Pokoje pro 2 osoby (12,6–16,4 m²) – 6 000 Kč/os. vč. záloh na služby, velký pokoj 22,7 m² pro 3 osoby – 5 000 Kč/os. vč. záloh."
        self.assertFalse(fees.read(text=text)["fees_known"])

    def test_a_note_that_describes_the_sites_figure(self):
        # bezrealitky: the owner gives a figure and, beside it, a note on what it is for
        got = fees.read(about=["elektřina", "topení, teplá a studená voda, výtahy, úklid"], stated=4800, stated_energy=True, rent=23000)
        self.assertEqual((got["fees"], got["energy_extra"], got["energy_in"]), (4800, None, True))
        got = fees.read(about=["Vodné a stočné, Vytápění, Elektřina společných prostor, Úklid, Výtah, Spotřeba el. energie"], stated=5000, stated_energy=False)
        self.assertEqual((got["fees"], got["energy_extra"], got["energy_in"]), (5000, None, True))
        # ... but a note that says the energy goes on the tenant's own contract still says so
        got = fees.read(about=["Energie: Elektřina a plyn se přepisují přímo na nájemce."], stated=2600, stated_energy=False)
        self.assertEqual((got["fees"], got["energy_extra"]), (2600, "energy"))

    def test_one_persons_share_is_worked_out_for_the_household(self):
        self.assertEqual(fees.per_person(300, "300.- Kč/ osobu", people=2), (600, 2))
        self.assertEqual(fees.per_person(600, "Je cena za osobu a jsou to zálohy na vodu a úklid domu.", people=2), (1200, 2))
        self.assertEqual(fees.per_person(400, "záloha spotřeba vody 400,- Kč /1 osoba", people=3), (1200, 3))
        self.assertEqual(fees.per_person(5800, "za 2 osoby", people=2), (5800, 2))                 # already for a household: left alone, and said so
        self.assertEqual(fees.per_person(300, "Výtah, úklid.\n(2 os. 600)", people=2), (300, None))   # the note prices another household: not guessed
        self.assertEqual(fees.per_person(500, "Internet", people=2), (500, None))
        self.assertEqual(fees.per_person(4500, None, people=2), (4500, None))


if __name__ == "__main__":
    unittest.main()
