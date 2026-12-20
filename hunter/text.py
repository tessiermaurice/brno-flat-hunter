import re
import unicodedata

# "3,5+1" is a 3+1 with a small extra room, not a 5+1.
LAYOUT_RE = re.compile(r"(?<![\d,.])([1-6])(?:[,.]5)?\s*\+\s*(kk|1)\b", re.I)
# "52,98 m²" is 52.98, not 98.
AREA_RE = re.compile(r"(?<![\d.,])(\d{2,3}(?:[.,]\d{1,2})?)\s*(?:m2|m²|m\^2|metr)", re.I)


def fold(s):
    """Lowercase and strip accents so 'Žabovřesky' matches 'zabovresky'."""
    s = unicodedata.normalize("NFKD", s or "")
    return "".join(c for c in s if not unicodedata.combining(c)).lower()


def parse_layout(text):
    m = LAYOUT_RE.search(text or "")
    if not m:
        return None
    return f"{m.group(1)}+{m.group(2).lower()}"


def parse_area(text):
    m = AREA_RE.search(text or "")
    return float(m.group(1).replace(",", ".")) if m else None


AGENCY_HINTS = re.compile(
    r"\b(realitn\w+ kancelá\w*|rk\b|ev\.?\s?č\.|makléř\w*|provize\s+\d|reality s\.r\.o)", re.I
)
PRIVATE_HINTS = re.compile(r"(bez provize|bez realitk|bez rk|přímo od majitel|majitel nabízí|soukrom)", re.I)


def looks_like_agency(text):
    if PRIVATE_HINTS.search(text or ""):
        return False
    return bool(AGENCY_HINTS.search(text or ""))


def outdoor_flags(text):
    t = fold(text)
    garden = bool(re.search(r"\b(zahrad|predzahrad)", t))
    outdoor = bool(re.search(r"\b(balkon|lodzi|teras)", t))
    return outdoor, garden


UNFURNISHED_RE = re.compile(r"nezarizen|nevybaven|bez nabytku|bez vybaveni|bez zarizeni")
PART_FURNISHED_RE = re.compile(r"castecne\s+(?:je\s+)?(?:zarizen|vybaven)|(?:zarizen|vybaven)\w*\s+castecne")
# "vybavena" alone is not enough: nearly every advert says the kitchen is "vybavena".
FURNISHED_RE = re.compile(
    r"(?:plne|kompletne|cely|cele)\s+(?:zarizen|vybaven)|\bzarizen\w*\s+byt|\bvybaven\w*\s+byt|byt\s+(?:je\s+)?(?:zarizen|vybaven)|s nabytkem|\bvybaveno\b"
)


def furnishing(text):
    """"no", "part" or "yes" when the advert says so in words, None when it does not."""
    t = fold(text)
    if UNFURNISHED_RE.search(t):
        return "no"
    if PART_FURNISHED_RE.search(t):
        return "part"
    if FURNISHED_RE.search(t):
        return "yes"
    return None


def place_pattern(name):
    """Regex that finds a place name in folded Czech text in any grammatical case.

    'Žabovřesky' must also match 'v Žabovřeskách', 'Černá Pole' also 'na Černých Polích'.
    """
    words = re.findall(r"[a-z]+", fold(name))
    stems = [re.sub(r"[aeiouy]+$", "", w) if len(w) > 3 else w for w in words]
    return re.compile(r"\b" + r"\w{0,3}\W+".join(map(re.escape, stems)) + r"\w{0,3}\b")


# Brno's neighbourhoods, for adverts whose address line is only a postcode (bazos).
NEIGHBOURHOODS = [
    "Bohunice", "Bosonohy", "Brněnské Ivanovice", "Bystrc", "Černá Pole", "Černovice", "Chrlice", "Dolní Heršpice",
    "Dvorska", "Holásky", "Horní Heršpice", "Husovice", "Ivanovice", "Jehnice", "Jundrov", "Kamenný vrch", "Kníničky",
    "Kohoutovice", "Komárov", "Komín", "Královo Pole", "Lesná", "Líšeň", "Maloměřice", "Masarykova čtvrť", "Medlánky",
    "Mokrá Hora", "Nový Lískovec", "Obřany", "Pisárky", "Ponava", "Přízřenice", "Řečkovice", "Sadová", "Slatina",
    "Soběšice", "Staré Brno", "Starý Lískovec", "Stránice", "Štýřice", "Trnitá", "Tuřany", "Útěchov", "Veveří",
    "Vinohrady", "Zábrdovice", "Žabovřesky", "Žebětín", "Židenice",
]
_WORD = r"(?:(?:Kpt|Gen|Plk|Nám|Tř|Sv|Dr|Prof|Ing|Mjr)\.|[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ][a-záčďéěíňóřšťúůýž]+(?!\w)|třída|nábřeží|náměstí|nám\.)"
_NOT_STREETS = {"Nabízíme", "Pronájem", "Podnájem", "Byt", "Cena", "Nájem", "Brno", "Volný", "Kontakt", "Jedná", "Vhodný", "Interiér"}
# "ulice Merhautova", "ul.Arménská", "na ul. Kpt. Jaroše"; or an address with a house number, "Bratislavská 946/82"
_STREET_RE = re.compile(rf"\b(?:[Uu]lic[eií]|[Uu]l\.)\s*((?:{_WORD}\s?){{1,3}})|\b((?:{_WORD}\s){{1,2}})\d{{1,4}}/\d{{1,3}}[a-z]?\b")


# Under the roof: an attic flat, sloped ceilings, roof windows. "není podkrovní" does not count.
_ROOF_RE = re.compile(r"(?:podkrov\w*|mansard\w*|(?:sikm|zkosen)\w* (?:strop|sten|stech|podhled)\w*|"
                      r"strecni\w* okn\w*|stresn\w* okn\w*|pod strechou|vikyr\w*|podstresn\w*)")
_TOP_RE = re.compile(r"(?<![\d.])(\d{1,2})\s*\.?\s*(?:patr|podlazi|np)\w*\s*(?:/|z|ze)\s*(\d{1,2})(?!\d)|"
                     r"(?:patr|podlazi)\w*\s*:\s*(\d{1,2})\s*(?:/|z|ze)\s*(\d{1,2})(?!\d)|"
                     r"(?<!pred)posledni\w* (?:patr|podlazi)\w*|nejvyss\w* (?:patr|podlazi)\w*")


_NEG_BEFORE = re.compile(r"\b(?:neni|nema|nejde|nejedna|bez|zadn\w*|ne(?:ni|jsou) (?:to|tu|zde))\b[^.,;!?\n]*$")
_NEG_AFTER = re.compile(r"^\w*\s+(?:neni|nema|nejsou)\b")
_ABOVE = re.compile(r"\bnad (?:bytem|nami)\b[^.;!?\n]*$")


def under_roof(text):
    """"roof" when the advert says the flat is under the roof, "top" when it only says top floor, else None.

    "Byt není v podkroví", "nemá šikmé stropy", "Mansarda není", "Nad bytem je podkroví", "podkrovní prostory
    slouží jako sušárna" do not count, nor "není v posledním patře".
    """
    f = fold(text)
    said = lambda m: not (_NEG_BEFORE.search(f[max(0, m.start() - 60):m.start()]) or _NEG_AFTER.match(f[m.start():m.start() + 40]))  # noqa: E731
    for m in _ROOF_RE.finditer(f):
        if said(m) and not _ABOVE.search(f[max(0, m.start() - 60):m.start()]) and not re.match(r"\w*\s+(?:prostor|sklep|susar|pud)", f[m.start():]):
            return "roof"
    floors = [(m.group(1) or m.group(3), m.group(2) or m.group(4)) for m in _TOP_RE.finditer(f) if m.group(1) or m.group(3)]
    if any(a != b for a, b in floors):
        return None          # "4. patro ze 6": the floor is stated, and it is not the top one
    if any(a == b and int(a) >= 2 for a, b in floors):
        return "top"
    if any(said(m) for m in _TOP_RE.finditer(f) if not (m.group(1) or m.group(3))):
        return "top"
    return None


_STREETS = None


def street_spot(street, near=None, within_km=4.0):
    """Where a Brno street is, from OpenStreetMap (hunter/streets.json): (lat, lon) or None.

    The table holds one point per name, and towns around Brno have streets of the same name ("Nádražní"),
    so a point counts only near `near` (the advert's own rough position), or within 8 km of the centre.
    """
    global _STREETS
    if _STREETS is None:
        import json, os
        with open(os.path.join(os.path.dirname(__file__), "streets.json"), encoding="utf-8") as f:
            _STREETS = {fold(k): v for k, v in json.load(f)["streets"].items()}
    key = fold(street or "").strip()
    spots = _STREETS.get(key) or _STREETS.get("trida " + key)     # "Kpt. Jaroše" is "třída Kpt. Jaroše" on the map
    if not spots:
        return None
    if near is None:
        near, within_km = (49.1951, 16.6078), 8.0
    import math
    km = lambda p: math.hypot((p[0] - near[0]) * 111.2, (p[1] - near[1]) * 72.7)   # noqa: E731
    best = min(spots, key=km)
    return tuple(best) if km(best) <= within_km else None


def _hood(name):
    """A neighbourhood's name in any case; Líšeň drops its e: "v Líšni"."""
    return re.compile(r"\blisn\w{0,2}\b|" + place_pattern(name).pattern) if name == "Líšeň" else place_pattern(name)


def address_from_text(*texts):
    """"Merhautova, Černá Pole" from an advert's own words: the street it names ("ulice Merhautova",
    "ul. Kpt. Jaroše") and the first Brno neighbourhood written with a capital, in the first text that has one."""
    street = hood = None
    for t in texts:
        t = unicodedata.normalize("NFC", t or "")
        if not street and (m := _STREET_RE.search(t)):
            words = (m.group(1) or m.group(2)).split()
            while words and words[0] in _NOT_STREETS:
                words.pop(0)
            street = " ".join(words).strip(" .") or None
            # "Bratislavská 946/82": a name before a house number counts only when it is a known street
            if street and m.group(2) and not street_spot(street):
                street = None
        if not hood:
            f = fold(t)
            same = len(f) == len(t)          # positions in the folded text are positions in the text
            # "Lesná", never "lesní"; "Komín", never "komín". A sentence opening "Lesní park je…" capitalises the word
            # anyway: there the name counts only followed by a comma, a dash or the end, as in "Lesná, Dusíkova".
            found = [(m.start(), name) for name in NEIGHBOURHOODS for m in _hood(name).finditer(f)
                     if same and t[m.start()].isupper()
                     and not (re.search(r"(?:^|[.!?:\n]\s*)$", t[:m.start()]) and re.match(r"\s+[a-záčďéěíňóřšťúůýž]", t[m.end():]))]
            if found:
                hood = min(found)[1]
    if street and hood and fold(street) == fold(hood):
        street = None
    return ", ".join(x for x in (street, hood) if x) or None


PHONE_RE = re.compile(r"(?<![\d+])(?:\+|00)?(?:420)?[ \u00a0]?([67]\d{2}|[2-5]\d{2})[ \u00a0.\-]?(\d{3})[ \u00a0.\-]?(\d{3})(?!\d)")
EMAIL_RE = re.compile(r"[\w.+\-]+@[\w\-]+(?:\.[\w\-]+)+")


def contact(name=None, company=None, phones=(), emails=(), text=""):
    """Who to call or write to: what the site gives, plus any phone or e-mail written in the advert's own text.

    Only what a visitor sees without signing in. Returns None when there is nothing.
    """
    found_p = [("".join(m.groups())) for m in PHONE_RE.finditer(text or "")]
    found_e = EMAIL_RE.findall(text or "")
    tidy = []
    for p in list(phones) + found_p:
        digits = re.sub(r"\D", "", str(p or ""))
        digits = digits[-9:] if len(digits) >= 9 else ""
        if digits and digits not in tidy:
            tidy.append(digits)
    mails = []
    for e in list(emails) + found_e:
        e = (e or "").strip().strip(".").lower()
        if e and "@" in e and e not in mails:
            mails.append(e)
    out = {"name": (name or "").strip() or None, "company": (company or "").strip() or None,
           "phones": ["+420 " + " ".join((d[:3], d[3:6], d[6:])) for d in tidy[:3]], "emails": mails[:2]}
    return out if any(out.values()) else None


BY_ROOM_RE = re.compile(
    r"pokoj\w*\s*(c\.|cislo|#)?\s*\d\s*[:\-–]\s*\d{1,2}[ .\u00a0]?\d{3}\s*(,-)?\s*kc"      # "Pokoj č. 1: 12 000 Kč"
    r"|po\s+(jednotlivych\s+)?pokojich|pronaj\w+\s+(se\s+)?(jednotliv\w+\s+)?pokoj[eu]\b(?!\s*\+)"   # "po pokojích", "pronajímají se pokoje"
    r"|(cena|najem\w*)\s+za\s+(1\s+|jeden\s+)?pokoj|kc\s*/\s*pokoj|za\s+pokoj\s+a\s+mesic"
    # "Vhodné pro spolubydlení" describes a whole flat; only someone looking for a flatmate means a room.
    r"|hled\w+\s+(\w+\s+){0,2}spolubydl|volny\s+pokoj|volne\s+pokoje")


def rented_by_room(text):
    """True when the advert lets the flat room by room (a price per room, "po pokojích", flatmates wanted)."""
    return bool(BY_ROOM_RE.search(fold(text)))
