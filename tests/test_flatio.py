import os
import sys
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from hunter.sources import flatio  # noqa: E402

CFG = {"budget": {"hard_max": 28000}, "flat": {"min_area": 25}}


class FlatioTest(unittest.TestCase):
    CARD = """<div class="offer-card" data-id="11799">
      <div class="offer-card__top-wrapper" data-offer-data="{&quot;id&quot;:11799,&quot;price&quot;:760,&quot;type&quot;:&quot;apartment&quot;,&quot;bedrooms_count&quot;:1,&quot;location&quot;:{&quot;city_just_name&quot;:&quot;Brno&quot;,&quot;country&quot;:&quot;cz&quot;}}">
      <a class="offer-carousel__track offer-card__link" href="https://www.flatio.cz/pronajem/bytu/11799-stred-zabrdovice" aria-label="Zelený byt">
        <figure class="offer-carousel__slide"> <img src="https://app.flatio.com/cdn/upload/e/e4/foto--w-630--h-525.avif" width="630" height="525" class="image" alt="Zelený byt"> </figure> </a> </div>
      <span class="text u-fs-large u-fw-bold u-text-ellipsis"> Byt ve městě Brno </span>
      <span class="info-container-sub-title title"> <span class="u-text-ellipsis">Zelený byt</span> </span>
      <span class="offer-card-specs__item">1&nbsp;ložnice</span> <span class="offer-card-specs__item">32&nbsp;m<sup>2</sup></span>
      <div class="price__period u-fw-bold"> Dostupné od 1. 2. 2027 </div>
      <span class="price__before"> 23 200 Kč </span>
      <span class="price__total"><small><button type="button" class="button-plain price__prefix">od</button></small> 22 040 Kč<small> / 30 dní</small></span>
      <div class="price__benefits u-mt-1"> <span> Včetně všech služeb </span> <span class="bullet">·</span> <span> Bez kauce </span> </div> </div>"""
    PAGE = """<script type="application/ld+json">{"@context": "https://schema.org", "@graph": [{"@type": "Organization", "name": "Flatio"},
      {"@type": ["Apartment", "Product"], "name": "Zelený byt 1+kk", "description": "Světlý byt u parku.", "numberOfRooms": 1,
       "floorLevel": "5. nadzemní podlaží (4. patro)", "floorSize": {"@type": "QuantitativeValue", "value": 32, "unitCode": "MTK"},
       "amenityFeature": [{"@type": "LocationFeatureSpecification", "name": "Výtah", "value": true},
                          {"@type": "LocationFeatureSpecification", "propertyID": "buildingBalcony", "name": "Balkon", "value": true}],
       "additionalProperty": [{"@type": "PropertyValue", "propertyID": "furnished", "name": "Vybavený", "value": true}],
       "address": {"@type": "PostalAddress", "addressLocality": "Brno", "addressCountry": "CZ"},
       "geo": {"@type": "GeoCoordinates", "latitude": 49.1952801, "longitude": 16.6177389},
       "offers": {"@type": "Offer", "price": 22040, "priceCurrency": "CZK", "availabilityStarts": "2027-02-01",
                  "leaseLength": {"@type": "QuantitativeValue", "minValue": 14, "maxValue": 180, "unitCode": "DAY"},
                  "additionalProperty": [{"@type": "PropertyValue", "propertyID": "utilitiesIncluded", "value": true},
                                         {"@type": "PropertyValue", "propertyID": "securityDeposit", "value": 0, "unitCode": "CZK"}]}}]}</script>
      <div class="title-cont"> <h2 class="title"> Byt k pronájmu - Brno-Střed - Zábrdovice </h2> </div>
      <a href="#offer-owner" class="owner-info__name" tabindex="-1" aria-hidden="true"> Ondřej V. </a>
      <p class="text offer-description__text" data-clamped-text-target="text" > Světlý byt u parku. Úklid 500 Kč měsíčně. </p>"""

    def test_card(self):
        c = flatio.parse_card(self.CARD)
        self.assertEqual((c["id"], c["rent"], c["area"], c["layout"]), ("flatio:11799", 22040, 32, None))   # the lower price, not the crossed-out one
        self.assertEqual((c["url"], c["title"]), ("https://www.flatio.cz/pronajem/bytu/11799-stred-zabrdovice", "Zelený byt"))
        self.assertEqual((c["fees"], c["fees_known"], c["fees_note"]), (0, True, "Včetně všech služeb · Bez kauce"))
        self.assertEqual((c["city"], c["available_from"]), ("Brno", "2027-02-01"))
        self.assertIsNone(c["private"])   # the site does not say whether an owner or a firm lets the flat
        self.assertTrue(c["image"].endswith("foto--w-630--h-525.avif"))
        self.assertIsNone(flatio.parse_card("<div>an advertising tile</div>"))
        # A room in a shared flat: the site files it as a room and links it under /pokoje/.
        room = self.CARD.replace("&quot;apartment&quot;", "&quot;room&quot;").replace("/pronajem/bytu/", "/pronajem/pokoje/")
        self.assertIsNone(flatio.parse_card(room))
        self.assertIsNone(flatio.parse_card(self.CARD.replace("&quot;id&quot;:11799,", "&quot;id&quot;:")))   # broken data on the card
        self.assertEqual(flatio.parse_card(self.CARD.replace("Zelený byt</span>", "Byt 2 + kk u parku</span>"))["layout"], "2+kk")

    def test_advert_page(self):
        d = flatio.read_advert(self.PAGE, 22040)
        self.assertEqual((d["area"], d["layout"], d["floor"], d["furnished"]), (32, "1+kk", 4, "yes"))
        self.assertEqual((d["district"], d["city"]), ("Brno-Střed, Zábrdovice", "Brno"))
        # The site says services are in the price; a sum in the owner's own text does not change that.
        self.assertEqual((d["fees"], d["fees_known"], d["fees_note"]), (0, True, "Služby a internet v ceně nájmu · Kauce 0 Kč"))
        self.assertEqual((d["stay_min_days"], d["stay_max_days"]), (14, 180))
        self.assertEqual(d["contact"], {"name": "Ondřej V.", "company": None, "phones": [], "emails": []})
        self.assertAlmostEqual(d["lat"], 49.1952801)
        self.assertAlmostEqual(d["lon"], 16.6177389)
        self.assertTrue(d["outdoor"])     # "Balkon" is in the site's own list of what the flat has
        self.assertIsNone(d["garden"])
        self.assertNotIn("roommate", d)
        self.assertEqual(d["parser"], flatio.PARSER)
        # The pub's terrace next door is not the flat's; a garden is only ever named in the owner's text.
        pub = flatio.read_advert(self.PAGE.replace('"name": "Balkon", "value": true', '"name": "Trouba", "value": true')
                                 .replace("u parku. Úklid", "u hospůdky s venkovní terasou, se zahradou. Úklid"))
        self.assertEqual((pub["outdoor"], pub["garden"]), (None, True))

    def test_fetch_takes_the_freshest_card_and_opens_only_new_adverts(self):
        pages = {
            flatio.SEARCH: self.CARD + self.CARD.replace("11799", "444").replace("22 040 Kč", "28 500 Kč"),   # 444 is over the budget today
            flatio.SEARCH + "&page=2": self.CARD,                       # past its last page the search shows the first again
            flatio.LISTS[0]: self.CARD.replace("11799", "222") + self.CARD.replace("11799", "555").replace("32&nbsp;m", "22&nbsp;m"),   # 555 is too small
            # The big landing page is a kept copy: yesterday's prices of two offers, and one more offer.
            flatio.LISTS[1]: self.CARD.replace("22 040 Kč", "21 000 Kč") + self.CARD.replace("11799", "444") + self.CARD.replace("11799", "333"),
        }
        asked = []

        def get_text(url):
            asked.append(url)
            if "/pronajem/bytu/333-" in url:
                raise OSError("connection dropped")
            return pages.get(url, self.PAGE)

        with mock.patch.object(flatio, "get_text", get_text):
            items = flatio.fetch(CFG, {"flatio:222"})
            # 444 and 555 are left out, as another site's own price and size filter would leave them out.
            self.assertEqual([i["id"] for i in items], ["flatio:11799", "flatio:222", "flatio:333"])
            self.assertEqual((items[0]["rent"], items[0]["district"]), (22040, "Brno-Střed, Zábrdovice"))
            self.assertIn("stay_max_days", items[0]["detail_keys"])
            self.assertNotIn("detail_keys", items[1])                   # already stored: its page is not opened again
            self.assertEqual((items[2]["detail_error"], items[2]["rent"]), ("connection dropped", 22040))   # the card is kept
            opened = [u for u in asked if "/pronajem/bytu/" in u]
            self.assertEqual(opened, [items[0]["url"], items[2]["url"]])   # no page asked for that is not needed
            self.assertNotIn(flatio.SEARCH + "&page=3", asked)
            pages[flatio.LISTS[1]] = "<html>a page with no offers</html>"
            with self.assertRaises(ValueError):                         # said out loud, or its flats would count as gone
                flatio.fetch(CFG, set())

    def test_floor_room_and_broken_page(self):
        self.assertEqual(flatio.read_advert(self.PAGE.replace("5. nadzemní podlaží (4. patro)", "1. nadzemní podlaží (přízemí)"))["floor"], 0)
        # Filed as a flat, but the owner lets one room of it.
        self.assertTrue(flatio.read_advert(self.PAGE.replace("Zelený byt 1+kk", "Pokoj k pronájmu v bytě 3+1"))["roommate"])
        with self.assertRaises(ValueError):
            flatio.read_advert("<html><body>Stránka nenalezena</body></html>")


if __name__ == "__main__":
    unittest.main()
