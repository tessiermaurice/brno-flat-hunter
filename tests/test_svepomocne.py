import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from hunter import store  # noqa: E402
from hunter.sources import svepomocne  # noqa: E402


class SvepomocneTest(unittest.TestCase):
    # A card as the list is cut: everything after '<div class="item-listing-wrap'.
    CARD = """ hz-item-gallery-js card" data-images="[]"> <div class="item-header">
      <div class="labels-wrap labels-right"> <a href="/inzerarty/prodej" class="label-status label status-color-28" target="_blank"> Pronájem </a> </div>
      <ul class="item-tools"> <li class="item-tool item-preview" title="Náhled"> <span class="hz-show-lightbox-js" data-listid="172632"> </span> </li> </ul>
      <a href="/nemovitost/pronajem-bytu-2-kk-dukelska-trida-brno" class="listing-featured-thumb hover-effect" target="_blank">
        <img src="/advertImg/6af339c2a46e8/6af339c2a50d0.jpg" alt="Pronájem bytu 2+kk - Dukelská třída, Brno" class="img-fluid"> </a> </div>
      <div class="item-body flex-grow-1">
      <h2 class="item-title"> <a href="/nemovitost/pronajem-bytu-2-kk-dukelska-trida-brno" target="_blank">Pronájem bytu 2+kk - Dukelská třída, Brno</a> </h2>
      <ul class="item-price-wrap hide-on-list"> <li class="item-price"> 15 300 Kč /měsíc </li> <li class="item-sub-price"> Poplatky: 3 200 Kč </li> </ul>
      <address class="item-address">317/55, Dukelská třída, Husovice, Brno-sever, Brno, okres Brno-město, Jihomoravský kraj, 614 00, Česko</address>
      <ul class="item-amenities item-amenities-with-icons">
        <li class="h-dispozice"> <i class="fas fa-home mr-1"></i> <span class="item-amenities-text">Dispozice:</span> <span>2+kk</span> </li>
        <li class="h-area"> <i class="mr-1"></i> <span class="hz-figure">32</span> <span class="area_postfix">m²</span> </li>
        <li class="h-type"> <span>Byt</span> </li> </ul> </div> </div>"""
    PAGE = """<div class="page-title"> <h1>Pronájem bytu 2+kk - Dukelská třída, Brno</h1> </div>
      <table><tbody> <tr> <th>Nájemné</th> <td class="text-right"> <strong> 15 300 Kč /měsíc </strong> </td> </tr>
        <tr> <th>Poplatky</th> <td class="text-right"> <strong> 3 200 Kč </strong> </td> </tr>
        <tr> <th>Kauce</th> <td class="text-right"> <strong> 30 000 Kč </strong> </td> </tr> </tbody></table>
      <div class="property-description-wrap" id="property-description-wrap"> <div class="block-content-wrap" style="white-space: normal;">
        <p><b>Kauce: </b> 30 000 Kč </p> <p>Pronajmu byt po rekonstrukci, elektřina se platí zvlášť. Volejte 777 123 456.</p> </div> </div>
      <div class="property-detail-wrap" id="property-detail-wrap"> <ul class="list-2-cols list-unstyled property-details-list">
        <li> <strong>ID inzerátu:</strong> <span>172632</span> </li> <li> <strong>Typ nemovitosti:</strong> <span>Byt</span> </li>
        <li class="dispozice"> <strong>Dispozice:</strong> <span> <span>2+kk</span> </span> </li>
        <li> <strong>Celková podlahová plocha:</strong> <span>32.5 m²</span> </li> <li> <strong>Podlaží:</strong> <span>3</span> </li>
        <li> <strong>Zařízení:</strong> <span>Částečně zařízený</span> </li> </ul> </div>
      <div class="property-features-wrap" id="property-features-wrap"> <ul class="list-3-cols list-unstyled"> <div> <li> <i class="houzez-icon"></i>Balkón </li> </div> </ul> </div>
      <script> window.advertisementData = { latitude: 49.211725, longitude: 16.635402, name: "Pron\\u00e1jem bytu", address: "Dukelsk\\u00e1 t\\u0159\\u00edda" }; </script>"""

    def test_card(self):
        c = svepomocne.parse_card(self.CARD)
        self.assertEqual((c["id"], c["rent"], c["layout"], c["area"]), ("svepomocne:172632", 15300, "2+kk", 32))
        self.assertEqual(c["url"], "https://www.realitysvepomocne.cz/nemovitost/pronajem-bytu-2-kk-dukelska-trida-brno")
        self.assertEqual((c["district"], c["city"]), ("Dukelská třída 317/55, Husovice, Brno-sever", "Brno"))
        self.assertEqual((c["fees"], c["fees_known"]), (3200, True))
        self.assertTrue(c["private"])
        self.assertEqual(c["image"], "https://www.realitysvepomocne.cz/advertImg/6af339c2a46e8/6af339c2a50d0.jpg")
        self.assertNotIn("published", c)   # the site shows no date and this address carries none
        self.assertNotIn("approx", c)      # a street is named, so the pin is on it
        self.assertIsNone(svepomocne.parse_card("<div>an advertising tile</div>"))

    def test_only_flats_to_rent_are_kept(self):
        self.assertIsNone(svepomocne.parse_card(self.CARD.replace("<span>Byt</span>", "<span>Samostatný pokoj</span>")))
        self.assertIsNone(svepomocne.parse_card(self.CARD.replace("15 300 Kč /měsíc", "4 500 000 Kč")))          # a flat for sale
        self.assertIsNone(svepomocne.parse_card(self.CARD.replace('data-listid="172632"', 'data-listid="23745"')))  # placed years ago
        self.assertIsNone(svepomocne.parse_card(self.CARD.replace('<h2 class="item-title">', "<h2>")))            # no link to the advert

    def test_date_fees_and_rough_position(self):
        # Some adverts end their address with the second they were placed (22:40 on 18 December in Brno).
        dated = svepomocne.parse_card(self.CARD.replace("dukelska-trida-brno", "dukelska-trida-brno-1797630015"))
        self.assertEqual(dated["published"], "2026-12-18")
        blank = svepomocne.parse_card(self.CARD.replace("Poplatky: 3 200 Kč", "Poplatky: 0 Kč"))   # the owner left the field empty
        self.assertEqual((blank["fees"], blank["fees_known"]), (None, False))
        only_district = self.CARD.replace("317/55, Dukelská třída, Husovice, Brno-sever, Brno,", "Husovice, Brno-sever, Brno,")
        c = svepomocne.parse_card(only_district)
        self.assertEqual((c["district"], c["approx"]), ("Husovice, Brno-sever", True))
        village = svepomocne.parse_card(self.CARD.replace("317/55, Dukelská třída, Husovice, Brno-sever, Brno, okres Brno-město", "Legionářská, Kuřim, okres Brno-venkov"))
        self.assertIsNone(village["city"])   # the county around Brno is not Brno

    def test_fetch_dates_an_advert_by_the_ones_numbered_after_it(self):
        card = svepomocne.CARD_SPLIT + self.CARD
        newest = card.replace("172632", "172700").replace("dukelska-trida-brno", "novy-byt-1797630015")          # placed 18 December
        room = card.replace("172632", "172650").replace("dukelska-trida-brno", "pokoj-1797489607").replace("<span>Byt</span>", "<span>Samostatný pokoj</span>")
        dear = card.replace("172632", "172640").replace("15 300 Kč /měsíc", "29 900 Kč /měsíc")                   # over the budget
        tiny = card.replace("172632", "172641").replace('"hz-figure">32<', '"hz-figure">24<')                     # under the smallest size
        pages = {
            svepomocne.LIST: newest + room + dear + tiny,                                                        # the room was placed 17 December
            svepomocne.LIST + "?page=2": card + '<aside id="sidebar">' + card.replace("172632", "999999") + "</aside>",   # beside the list: other towns
            svepomocne.LIST + "?page=3": "<html>a page past the last one</html>",
        }
        asked = []

        def get_text(url):
            asked.append(url)
            return pages.get(url, self.PAGE)

        with mock.patch.object(svepomocne, "get_text", get_text):
            items = svepomocne.fetch({"budget": {"hard_max": 28000}, "flat": {"min_area": 25}}, {"svepomocne:172700"})
        # The room, the flat over the budget and the one under the smallest size are left out, and their pages never asked for.
        self.assertEqual([i["id"] for i in items], ["svepomocne:172700", "svepomocne:172632"])
        self.assertEqual((items[0]["published"], items[0].get("published_by")), ("2026-12-18", None))
        self.assertNotIn("detail_keys", items[0])                       # already stored: its page is not opened again
        # No date of its own, but numbered before the room of 17 December: placed that day at the latest.
        self.assertEqual((items[1].get("published"), items[1]["published_by"]), (None, "2026-12-17"))
        self.assertEqual((items[1]["area"], items[1]["floor"]), (32.5, 3))
        self.assertEqual(asked, [svepomocne.LIST, svepomocne.LIST + "?page=2", items[1]["url"], svepomocne.LIST + "?page=3"])

        # The room is let and leaves the list: the next dated advert above is a day later. The store keeps the first bound.
        state = {"listings": {}}
        store.merge(state, items, {"svepomocne"})
        pages[svepomocne.LIST] = newest
        with mock.patch.object(svepomocne, "get_text", get_text):
            again = svepomocne.fetch({"budget": {"hard_max": 28000}, "flat": {"min_area": 25}}, set(state["listings"]))
        self.assertEqual((again[1]["id"], again[1]["published_by"]), ("svepomocne:172632", "2026-12-18"))
        store.merge(state, again, {"svepomocne"})
        self.assertEqual(state["listings"]["svepomocne:172632"]["published_by"], "2026-12-17")

    def test_a_block_page_or_a_lost_page_is_said_out_loud(self):
        card = svepomocne.CARD_SPLIT + self.CARD
        for first in ("<html>Access denied</html>", "<p>61 Nemovitostí bez provize</p>" + card):   # no list at all; 1 advert of 61
            with mock.patch.object(svepomocne, "get_text", lambda url: first if url == svepomocne.LIST else self.PAGE if "/nemovitost/" in url else ""):
                with self.assertRaises(ValueError):
                    svepomocne.fetch({"budget": {"hard_max": 28000}, "flat": {"min_area": 25}}, set())
        self.assertFalse(svepomocne._has_street("Juliánov, Brno-Židenice, Brno, okres Brno-město"))

    def test_advert_page(self):
        d = svepomocne.read_advert(self.PAGE, 15300, 3200)
        self.assertEqual((d["area"], d["layout"], d["floor"], d["furnished"]), (32.5, "2+kk", 3, "part"))
        self.assertEqual((d["fees"], d["fees_known"], d["energy_extra"]), (3200, True, "electricity"))
        self.assertEqual(d["fees_note"], "Poplatky: 3 200 Kč · Kauce: 30 000 Kč")
        # The deposit line the site puts on top of the text is not the owner's writing.
        self.assertEqual(d["description"], "Pronajmu byt po rekonstrukci, elektřina se platí zvlášť. Volejte 777 123 456.")
        self.assertEqual(d["contact"]["phones"], ["+420 777 123 456"])   # only because the owner wrote it into the text
        self.assertAlmostEqual(d["lat"], 49.211725)
        self.assertAlmostEqual(d["lon"], 16.635402)
        self.assertTrue(d["outdoor"])
        self.assertEqual(d["parser"], svepomocne.PARSER)
        self.assertIsNone(svepomocne.read_advert(self.PAGE.replace(" Volejte 777 123 456.", ""))["contact"])
        with self.assertRaises(ValueError):
            svepomocne.read_advert("<html><body>Inzerát nenalezen</body></html>")


if __name__ == "__main__":
    unittest.main()
