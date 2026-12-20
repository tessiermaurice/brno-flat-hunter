"""What an advert says the tenant pays every month on top of the rent.

Adverts say it a dozen ways: "+ 3 000 Kč zálohy na služby a energie", "+ energie 5 000 Kč",
"služby 1 000 Kč a přepis elektřiny a plynu na nájemce", "včetně inkasa". read() turns the site's own
price note, or failing that the advert's text, into one monthly figure, and reports electricity or gas
that still comes on top of that figure without an amount, so the page never shows a total that is too low.
"""
import re

from .text import fold

PEOPLE = 2                      # the household the figures are worked out for; run.load_config sets it from config.toml
FEE_MIN, FEE_MAX = 200, 12000   # a monthly figure outside this is a deposit, the rent or a typo
SUM_MAX = 20000                 # fees that add up to more than the rent (or this, when the rent is unknown) are a misreading
BARE_MIN = 300                  # a number with no word beside it, in a price note, counts from here up
UPPER = "ABCDEFGHIJKLMNOPQRSTUVWXYZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ"

_FLAT = {}


def flat(text):
    """Lower case without accents, one character out for each one in, so positions stay true."""
    out = []
    for c in text or "":
        f = _FLAT.get(c)
        if f is None:
            f = _FLAT[c] = (fold(c) or " ")[0]
        out.append(f)
    return "".join(out)


# 3 000 / 3.000 / 3,369 / 3000 / 5 tis. / 4 tisíce, with an optional ",-" and "Kč" behind it.
_AMOUNT = re.compile(
    r"(?<![\w/])(?<!\d[.,])(?:(?P<tis>\d{1,2}(?:[.,]\d)?)\s*tis(?:ic\w*)?\b\.?|(?P<num>\d{1,3}(?:[ .,]\d{3})+|\d{3,6})(?!\d))"
    r"(?:,\d\d(?!\d))?(?P<cur>(?:\s?,\s?[-–=]+|\s?\.[-–]+)?\s*(?:kc\b|czk\b|korun\b)?)"
)
_UNIT = re.compile(r"\s*(?:m2\b|m\b|metr|km\b|min\b|let\b|%|mbit|kwh|ks\b|kusu|os\b|osob|x\b|w\b|l\b)")

# What the words beside an amount say it is. Order matters: the first pattern that fits wins.
_LABELS = [
    # paid once, never part of the monthly cost
    ("once", r"poplat\w* za (?:podnajem|zprostredkovani|sepsani|rezervaci|smlouv\w*)|administrativn\w* poplat\w*|"
             r"rezervacn\w* (?:poplat\w*|zaloh\w*|jistot\w*)|vstupni\w* naklad\w*|kauc\w*|jistot\w*|jistin\w*|"
             r"depozit\w*|deposit\w*|proviz\w*|commission\w*|\brk\b|realitn\w*|pravn\w+ servis\w*|odstupn\w*|\bpodnajem\b"),
    # optional extras, left out of the total
    ("extra", r"parkov\w*|parking\w*|garaz\w*|\bstani\b|internet\w*|wi-?fi\b|\bupc\b|televiz\w*|\btv\b"),
    ("all", r"inkas\w*|(?:celkov\w+ )?(?:mesicni\w* )?naklad\w* na (?:bydleni|provoz)"),     # everything you pay to live there
    ("total", r"celkov\w+ (?:mesicni\w* )?(?:platb\w*|cen\w*|naklad\w*|castk\w*)|\bcelkem\b|\bdohromady\b"),
    ("serv", r"(?:spol\.|spolecn\w+) ?(?:elektrin\w*|elektrik\w*|el\. ?energi\w*)|(?:elektrin\w*|elektrik\w*) (?:ve |v )?(?:spolecn\w+|spol\.)"),
    ("el", r"elektrin\w*|elektrik\w*|elekrin\w*|elektrick\w+ energi\w*|\bel\.? ?energi\w*|elektromer\w*|\bel\.(?= a |,| ,| \+|$)"),
    ("gas", r"\bplyn(?:u|em|e)?\b|plynomer\w*"),
    ("energy", r"energi\w*|nergi[ei]\b|\benergy\b|\butilit\w*"),
    ("serv", r"sluzb\w*|sluzeb\w*|sluzyb\w*|pausal\w*|\bvod[auyoe]\b|vodne\w*|stocne\w*|\btuv\b|\btopeni\b|\bteplo\b|\btepla\b|"
             r"vytapeni\w*|uklid\w*|vytah\w*|odpad\w*|fond\w* oprav|\bsvj\b|\bosv\b|\bservices?\b"),
    ("fee", r"poplat\w*|zaloh\w*|naklad\w*|mesicni\w* platb\w*|\bfees?\b|\bcharges?\b"),
    ("rent", r"najemne\w*|\bnajem\b|\bnajmu\b|\bnajmem\b|podnajemne\w*|\brent\b"),
    ("price", r"\bcena\b"),     # "Cena 23 900 Kč a zálohy 4 866 Kč": a price, so not a fee; which price is not said
]
_LABEL = re.compile("|".join(f"(?P<k{i}>{pat})" for i, (name, pat) in enumerate(_LABELS)))
_KIND = {f"k{i}": name for i, (name, pat) in enumerate(_LABELS)}
ENERGY = {"el", "gas", "energy"}
REAL = ENERGY | {"serv", "all"}     # words that name a real monthly payment
MONTHLY = REAL | {"fee"}            # "zálohy", "poplatky": a monthly payment, not said for what

_MARK = re.compile(
    r"(?P<out>\bbez\b|\bmimo\b|\bkrome\b|\bnezahrnuj\w*|\bneobsahuj\w*|ne(?:ni|jsou) (?:vcetne|v cene|zahrnut\w*|soucasti\w*)|\bnad ramec\b)|"
    r"(?P<inc>\bvcetne\b|\bvc\b\.?|\bv cene\b|\bzahrnut\w*|\bzahrnuj\w*|\bobsahuj\w*|\bi s\b|\bcena s\b)"
)
_TRANSFER = re.compile(
    r"prepis\w*|prepsa\w*|prevod\w*|preved\w*|prevad\w*|prihlas\w*|\bhlasi\b|na najem\w+|na sebe\b|na sve jmeno|na vlastni jmeno|"
    r"na jmeno najem\w+|primo dodavatel\w*|dle (?:skutecne |vlastni )?spotreby|podle (?:skutecne |vlastni )?spotreby|vlastni spotreb\w*"
)
# "energie se nepřepisují na nájemce" says the opposite
# "elektřinu a plyn si nájemce hradí samostatně": paid apart, whatever figure stands beside it
_APART = re.compile(r"samostatn\w*|\bzvlast\w*|\bextra\b|\bnavic\b|\bhradi\b|\bplati\b|\bsam\b|\bsami\b")
_WITHIN = re.compile(r"\bv cene\b|\bvcetne\b|\bvc\.|zahrnut\w*|zahrnuj\w*|soucast\w*")
_NOT = re.compile(r"\bne(?:prepis|prepsa|prevad|preved|prevod|prihlas|hradi|plati|ni treba|ni nutn)\w*")


def _transfer(f, lo, hi):
    return bool(_TRANSFER.search(f, lo, hi)) and not _NOT.search(f, lo, hi)


_E_EL = r"(?:elektrin\w*|elektrik\w*|elekrin\w*|elektrick\w+ energi\w*|\bel\.? ?energi\w*|elektromer\w*)"
_E_GAS = r"(?:\bplyn(?:u|em|e)?\b|plynomer\w*)"
_E_ANY = rf"(?:{_E_EL}|{_E_GAS}|energi\w*)"
_E_LIST = rf"{_E_ANY}(?:\s*(?:,|a|i|/|-)\s*(?:\w+\s+){{0,2}}?{_E_ANY}){{0,3}}"
# In running text an energy word alone means nothing ("plynový kotel", "nové rozvody elektřiny"):
# only these ways of saying "you pay it yourself, on top" count.
_TEXT_ON_TOP = [re.compile(p) for p in (
    # "přepis elektřiny a plynu na nájemce", "převod energií"
    rf"(?:prepis\w*|prepsa\w*|prevod\w*|preved\w*|prevad\w*|prihlas\w*)\s+(?:\w+\s+){{0,3}}?(?P<e>{_E_LIST})",
    # "elektřina a plyn se převádí na nájemce", "energie si nájemce hradí sám", "elektřinu si hlásí na své jméno"
    rf"(?P<e>{_E_LIST})(?P<gap>[^.;+\n]{{0,60}}?)(?:prepis\w*|prepsa\w*|prevad\w*|preved\w*|prevod\w*|prihlas\w*|\bhlasi\b|na najem\w+|na sebe\b|"
    rf"na sve jmeno|na vlastni jmeno|primo dodavatel\w*|(?:hradi|plati)\s+(?:si\s+)?najem\w+|najem\w+\s+(?:si\s+)?(?:hradi|plati)|hrazen\w*\s+najem\w+|"
    rf"(?:hradi|plati|uctuj\w*)\s+(?:se\s+)?(?:zvlast|extra|navic|primo)|se\s+(?:hradi|plati)\s+(?:zvlast|extra|navic|primo))",
    # "nájemce si hradí elektřinu"
    rf"najem\w+\s+(?:si\s+)?(?:hradi|plati|zajist\w*|prevad\w*|prepis\w*|prevede|resi)\s+(?:\w+\s+){{0,3}}?(?P<e>{_E_LIST})",
    # "cena je bez energií", "nájem nezahrnuje energie"   (never "bez plynu": that is a flat with no gas)
    r"(?:\bbez|\bmimo|\bkrome|nezahrnuj\w*|neobsahuj\w*|ne(?:ni|jsou) (?:v cene|zahrnut\w*|soucasti\w*)(?: najm\w*| najemneho)?)\s+(?:\w+\s+){0,2}?(?P<e>energi\w*)",
    rf"(?P<e>{_E_LIST})\s+(?:\w+\s+){{0,2}}?ne(?:ni|jsou)\s+(?:v cene|zahrnut\w*|soucasti\w*)",
    # "+ energie", "plus elektřina", with no figure behind it
    rf"(?:(?:(?<=\d\d\d)|(?<=[^\d+]))\+|\bplus\b)\s*(?:[^\W\d]+\s+){{0,2}}?(?P<e>{_E_LIST})(?!\w)(?!\s*(?:\(|:|-|=)?\s*(?:cca|ca|asi|okolo|zhruba)?\.?\s*\d)",
)]
_FEE_WORD = r"(?:poplatk\w*|energi\w*|sluzb\w*|sluzeb|inkas\w*|zaloh\w*)"
# "Nájemné 15 000 Kč včetně služeb a energií": only with a price word close by, because
# "občanská vybavenost včetně služeb" says nothing about what you pay.
_TEXT_INCLUDED = re.compile(
    r"(?:cen\w+|najem\w*|najm\w+|platb\w+|\bkc\b|,-|mesicne|mesic|\bmes\b\.?)[^.;\n]{0,50}?(?<!ne )(?<!neni )(?:\bvcetne|\bvc\.?|zahrnuje|\bi s\b|\bje s\b|\bs\b(?=\s+(?:inkas|energi|poplatk|zaloh))|\bse\b(?=\s+sluzb))\s+"
    r"(?:vsech\w*\s+|veskery\w*\s+)?(?:najem\w+\s*(?:,|a)\s*)?"
    rf"(?P<what>{_FEE_WORD}(?:\s*(?:,|a|i)\s*(?:\w+\s+)?(?:{_FEE_WORD}|internet\w*|vod\w*|elektrin\w*|plyn\w*))*)"
)
# "V ceně měsíčního nájmu je kalkulována paušálně i cena za odběr elektřiny, vody a topení"
_TEXT_INCLUDED2 = re.compile(
    r"\bv cene\s+(?:mesicniho\s+)?(?:najm\w+|najemneho|pronajmu)\s+(?:je|jsou)\s+(?:\w+\s+){0,6}?"
    rf"(?P<what>(?:{_FEE_WORD}|elektrin\w*|plyn\w*|vod[yua]\b|topeni\b|teplo\b)(?:\s*(?:,|a|i)\s*(?:\w+\s+)?(?:{_FEE_WORD}|internet\w*|vod\w*|elektrin\w*|plyn\w*|topeni\b|teplo\b))*)"
)
# "Zařídíme přepis energií": the agency's offer of help. It shows the energy runs on the tenant's own contracts,
# but it is not a sentence about what the stated figure holds.
_OFFER = re.compile(r"(?:zaridime|zajistime|vyridime|pomuzeme|pomoc\w*|asistenc\w+|servis\w*)\s+(?:\w+\s+){0,3}?$")
# "Cena již zahrnuje náklady 4 000 Kč na energie": a figure that is inside the price, not on top of it
_INSIDE = re.compile(r"(?:\bcen\w+|\bnajem\w*|\bnajm\w+)\s+(?:\w+\s+){0,3}?(?:zahrnuje|obsahuje|je\s+vcetne)\s+(?:\w+\s+){0,4}?$|"
                     r"\bv\s+cene\s+(?:\w+\s+){0,5}?$")
# Electricity that also heats the flat is a far bigger bill than electricity for the lights
_EL_HEAT = re.compile(r"primotop\w*|elektrokot\w*|elektrick\w+ (?:topeni|vytapeni|kot\w+|podlahov\w+ \w+|radiator\w*|konvektor\w*)|"
                      r"(?:topeni|vytapeni)\s+(?:\w+\s+){0,2}?(?:elektrick\w+|elektrin\w+)|akumulacn\w+ kamn\w*|tepeln\w+ cerpadl\w*|infrapanel\w*")
_WORD_N = (("jedn", 1), ("dve", 2), ("dva", 2), ("dvou", 2), ("tri", 3), ("trech", 3), ("ctyr", 4))
_FOR_N = re.compile(r"(?<![\d.,])([2-6])\s*\.?\s*os(?:ob\w*|\b\.?)|\b(dve|dva|dvou|tri|trech|ctyr)\w*\s+osob\w*|"
                    r"\b(?:pri|pro)\s+(?:vetsi\w*|vice|vyssi\w*)\s+(?:poct\w*|osob\w*)")
_FOR_ONE = re.compile(r"(?:\(|/|\bpro\s+|\bza\s+|\bna\s+|-\s*)\s*(?:1|jedn\w+)\s*\.?\s*os(?:ob\w*|\b\.?)")
_RATE = re.compile(r"/\s*os(?:ob\w*|\b\.?)|\b(?:za|na)\s+osobu\b|^\s*osoba\b|\bosoba\s*/\s*mes|\bza hlavu\b")
_BEFORE_N = re.compile(r"(?:pro|pri|za)\s+(\d|jedn\w+|dve|dva|dvou|tri|trech|ctyr\w*)\s+osob\w*[\s:]*$")
_EXTRA_PERSON = re.compile(r"(?:kazd\w+\s+)?dals\w+\s+(?:osob\w*|clen\w*)[\s:+]*(?:za\s+)?$")


def _count(word):
    return int(word) if word.isdigit() else next(n for stem, n in _WORD_N if word.startswith(stem))




def _scan(text, mode, rent=None):
    """One field of an advert: the monthly amounts in it, and the payments it names without an amount.

    mode "note" is a site's own price note ("+ služby 3 000 Kč + elektřina"), where a bare number is a fee and a
    bare word is one more thing to pay. mode "about" is a note that describes a figure the site holds elsewhere
    ("vytápění, voda, elektřina"), where a bare word is something that figure covers. mode "text" is the advert's
    running text, where only an amount with a fee word beside it counts.
    """
    text = text or ""
    f = flat(text)
    brackets = [(m.start(), m.end()) for m in re.finditer(r"\([^()]{1,200}\)", f)]

    def listed(pos):
        """A "+" inside brackets, behind a word: one more of a list, not the start of a new item."""
        return any(s < pos < e and re.search(r"[^\W\d]", f[s + 1:pos]) for s, e in brackets)

    # Where one item ends and the next begins: "+" (not the one in "2+1"), ";", "|", a new line, a new sentence.
    hard = [m.start() for m in re.finditer(r"\+(?!\s*(?:kk\b|1\b))|(?<!\d)\+|(?<=\d\d\d)\+|[;|\n•]", f)]
    hard = [p for p in hard if not (f[p] == "+" and listed(p))]
    hard += [m.end() - 1 for m in re.finditer(r"[.!?]\s+(?=[" + UPPER + "])", text)]
    hard = sorted(set(hard))
    soft = [m.start() for m in re.finditer(r"(?<!\d),(?!\s?[-–=])|(?<=\d),(?![\d\s]?[-–=]|\d)", f)]   # a comma that is not inside "4,000" or "3 500,-"
    tokens = [{"kind": _KIND[m.lastgroup], "s": m.start(), "e": m.end(), "used": False} for m in _LABEL.finditer(f)]

    amounts = []
    for m in _AMOUNT.finditer(f):
        if _UNIT.match(f, m.end("num") if m.group("num") else m.end("tis")) or re.match(r"(?:230|400)\s*v\b", m.group(0) + f[m.end():m.end() + 3]):
            continue
        if m.group("tis"):
            value = int(float(m.group("tis").replace(",", ".")) * 1000)
        else:
            value = int(re.sub(r"\D", "", m.group("num")))
        money = bool(m.group("cur").strip()) or bool(m.group("tis"))
        if amounts and re.fullmatch(r"\s*(?:-|–|—|az)\s*", f[amounts[-1]["e"]:m.start()]):
            # "3000-3500 Kč": a range is one amount, taken in the middle
            amounts[-1].update(value=(amounts[-1]["value"] + value) // 2, e=m.end(), money=amounts[-1]["money"] or money)
            continue
        digits = m.group("num") or ""
        amounts.append({"value": value, "s": m.start(), "e": m.end(), "money": money,
                        "year": 1990 <= value <= 2035 and not money and digits.isdigit()})

    def before(points, lo, pos):
        return max([p + 1 for p in points if lo <= p < pos] or [lo])

    def after(points, pos, hi):
        return min([p for p in points if pos <= p < hi] or [hi])

    def bracket(a):
        """The brackets right behind an amount, if any."""
        m = re.match(r"\s*(?:/\s*mes\w*\.?\s*|mesicne\s*|za mesic\s*)?\(", f[a["e"]:a["e"] + 22])
        return next((b for b in brackets if b[0] == a["e"] + m.end() - 1), None) if m else None

    claimed = []    # brackets that only say what the amount before them is for
    for i, a in enumerate(amounts):
        prev_end = amounts[i - 1]["e"] if i else 0
        next_start = amounts[i + 1]["s"] if i + 1 < len(amounts) else len(f)
        lo, hi = before(hard, prev_end, a["s"]), after(hard, a["e"], next_start)
        a.update(kind=None, kinds=set(), who=None)
        # The words that say what the amount is: right before it, else right after it, else further back.
        for where, s, e in (("before", before(soft, lo, a["s"]), a["s"]), ("after", a["e"], after(soft, a["e"], hi)), ("before", lo, a["s"])):
            got = [t for t in tokens if not t["used"] and t["s"] >= s and t["e"] <= e]
            if not got or (where == "after" and rent and a["value"] == rent):     # the words behind the rent speak of what comes next
                continue
            # The nearest word and the words of its sort beside it: in "energie 2 400 + 600 elektrika, parkování 1 500"
            # the parking belongs to the next amount.
            order = got[::-1] if where == "before" else got
            near, got = order[0], order[:1]
            for t in order[1:]:
                gap = (t["e"], got[-1]["s"]) if where == "before" else (got[-1]["e"], t["s"])
                if where == "after" and (t["kind"] in MONTHLY) != (near["kind"] in MONTHLY):
                    break
                if {x["kind"] for x in got} & REAL and (_transfer(f, *gap) or _APART.search(f, *gap)):
                    # "elektřina se přepisuje na nájemce a zálohy na služby činí 3 000 Kč": the 3 000 is not electricity.
                    # But "elektřina se převádí na nájemce, nyní zálohy 800 Kč": the 800 is.
                    break
                got.append(t)
            if where == "before":
                tail = [t for t in tokens if not t["used"] and t["s"] >= a["e"] and t["e"] <= after(soft, a["e"], hi) and t["kind"] in MONTHLY]
                joined = re.match(r"\s*(?:/\s*mes\w*\.?)?\s*(?:na|za)\s", f[a["e"]:hi]) or (near["kind"] in MONTHLY and tail and not f[a["e"]:tail[0]["s"]].strip())
                if tail and joined and not _transfer(f, a["e"], tail[-1]["e"]) and not _APART.search(f, a["e"], tail[-1]["e"]):
                    got += tail
            kinds = {t["kind"] for t in got}
            for t in got:
                t["used"] = True
            if near["kind"] == "once":
                a["kind"] = "once"
            elif "total" in kinds and kinds & MONTHLY:
                a["kind"], a["kinds"], a["whole"] = "monthly", kinds & MONTHLY, not (kinds & ENERGY)    # "Celkem zálohy: 3 507 Kč"
            elif near["kind"] == "total":
                a["kind"] = "total"
            elif kinds & REAL:
                a["kind"], a["kinds"] = "monthly", kinds & MONTHLY
            elif "extra" in kinds:
                a["kind"] = "extra"
            elif "once" in kinds:
                a["kind"] = "once"
            elif "fee" in kinds:
                a["kind"], a["kinds"] = "monthly", {"fee"}
            else:
                a["kind"], a["named"] = ("rent", True) if "rent" in kinds else ("price", False)
            break
        span = bracket(a)
        inner = [b for b in amounts[i + 1:] if span and span[0] < b["s"] < span[1]]
        if span and len(inner) >= 2 and sum(b["value"] for b in inner) == a["value"]:
            a["parts"] = inner      # "2 089 Kč (provoz domu 321 Kč, voda 750 Kč, teplo 900 Kč, ...)": the brackets split it up
        elif span and not inner and a["kind"] in (None, "monthly") and not _transfer(f, *span) and not _APART.search(f, *span) \
                and not any(m.lastgroup == "out" for m in _MARK.finditer(f, *span)):
            # "5 000 Kč měsíčně (voda + elektřina)": the brackets say what the amount is for
            words = [t for t in tokens if not t["used"] and span[0] <= t["s"] and t["e"] <= span[1] and t["kind"] in MONTHLY]
            if a["kind"] == "monthly" or {t["kind"] for t in words} & REAL:
                a["kind"] = "monthly"
                a["kinds"] |= {t["kind"] for t in words}
                for t in words:
                    t["used"] = True
                claimed.append(span)
        if a["kind"] == "monthly" and FEE_MIN <= a["value"] <= FEE_MAX:
            lead = f[lo:a["s"]]
            if _INSIDE.search(lead) and not re.search(r"\bne(?:ni|jsou|zahrnuj\w*|obsahuj\w*)\b", lead):
                a["kind"] = "inside"
        # Who the amount is for: "/os.", "pro 2 osoby", "každá další osoba + 614 Kč".
        behind = f[a["e"]:min(hi, a["e"] + 48)]
        if i + 1 < len(amounts):
            behind = _BEFORE_N.sub("", behind)     # "..., při třech osobách 9 000 Kč" speaks of the next amount
        ahead = f[max(prev_end, a["s"] - 34):a["s"]]
        if _EXTRA_PERSON.search(ahead):
            a["who"] = ("extra", 1)
        elif m := _BEFORE_N.search(ahead):
            a["who"] = ("for", _count(m.group(1)))
        elif m := _FOR_N.search(behind):
            a["who"] = ("for", _count(m.group(1) or m.group(2) or "2"))
        elif _FOR_ONE.search(behind):
            a["who"] = ("for", 1)
        elif _RATE.search(behind):
            a["who"] = ("rate", 1)
        elif a["kind"] == "monthly":
            # "+ 3 505 Kč za energie + služby za osobu": the item right behind it has no amount of its own
            tail = f[hi:after(hard, hi + 1, next_start)]
            if re.search(r"\b(?:za|na) osobu\b", tail):
                a["who"] = ("rate", 1)

    for a in amounts:
        parts = a.get("parts") or []
        if parts and a["kind"] == "monthly":
            for b in parts:
                a["kinds"] |= b["kinds"] & MONTHLY
                b["kind"] = "part"
        elif parts and a["kind"] is None and any(b["kind"] == "monthly" for b in parts):
            a["kind"] = "sum"       # the parts are counted, so their total is not

    monthly, inside, rents, total_said = [], [], [], None
    for a in amounts:
        v, who = a["value"], (a["who"] or (None,))[0]
        if a["kind"] == "inside":
            inside.append(a)
            continue
        if rent and v == rent and a["kind"] != "once":
            a["kind"] = "rent"
        if a["kind"] is None and mode != "text" and not a["year"]:
            if BARE_MIN <= v <= FEE_MAX or (who == "extra" and 50 <= v <= FEE_MAX):
                a["kind"], a["kinds"] = "monthly", {"fee"}
            elif rent and rent < v <= rent + FEE_MAX and who is None:
                a["kind"] = "total"
        if a["kind"] == "total" and rent and FEE_MIN <= v <= FEE_MAX and v < rent * 0.6 and who is None:
            a["kind"], a["kinds"], a["whole"] = "monthly", {"fee"}, True      # a total far below the rent is the total of the fees
        if a["kind"] == "monthly" and not a["year"] and (50 if who in ("extra", "rate") else FEE_MIN) <= v <= FEE_MAX:
            monthly.append(a)
        elif a["kind"] == "rent" and v >= 3000 and a.get("named"):
            rents.append(v)
        elif a["kind"] == "total" and v >= 3000:
            total_said = v

    # Payments named without an amount: said to be on top, said to be included, or just mentioned.
    # strong: said in so many words ("přepis elektřiny na nájemce", "bez energií").
    # weak:   an energy word left without a figure beside items that have one ("služby 3 500 Kč + elektřina").
    # loose:  an energy word in a note that gives no figure at all ("+ energie").
    out = {"monthly": monthly, "strong": set(), "soft": set(), "weak": set(), "loose": set(), "named_in": set(), "fees_in": False, "fees_out": False,
           "rents": rents, "total_said": total_said, "mode": mode, "spots": [(a["s"], a["e"]) for a in monthly], "top_spots": []}
    for a in inside:
        out["fees_in"] = True
        out["named_in"] |= (a["kinds"] & ENERGY) | ({"energy"} if "all" in a["kinds"] else set())
        out["spots"].append((a["s"], a["e"]))
    if mode != "text":
        for t in tokens:
            if t["used"] or t["kind"] not in MONTHLY:
                continue
            lo, hi = before(hard, 0, t["s"]), after(hard, t["e"], len(f))
            marks = list(_MARK.finditer(f, lo, t["s"]))
            mark = marks[-1].lastgroup if marks else None
            piece = (before(soft, lo, t["s"]), after(soft, t["e"], hi))      # the words between the commas around it
            owner = max([a for a in monthly if lo <= a["e"] <= t["s"]], key=lambda a: a["e"], default=None)
            lead = f[owner["e"]:t["s"]] if owner else ""
            if t["kind"] in ENERGY:
                if _transfer(f, *piece):
                    out["strong"].add(t["kind"])    # "..., plyn přepis na nájemce" even behind a "včetně" earlier in the line
                elif owner and mark is None and re.search(r"\s[-–]\s|:|=|\btj\b|\btzn\b", lead) \
                        and not re.search(r"\bplus\b|\ba\s+(?:zaloh|poplat|platb)", lead) and not _transfer(f, lo, hi):
                    owner["kinds"].add(t["kind"])
                elif mark == "inc":
                    out["named_in"].add(t["kind"])
                    out["fees_in"] = True
                elif mark == "out" or _transfer(f, lo, hi):
                    out["strong"].add(t["kind"])
                elif mode == "about":
                    out["named_in"].add(t["kind"])
                else:
                    out["weak" if monthly else "loose"].add(t["kind"])
            elif mark == "inc":
                out["fees_in"] = True
                if t["kind"] == "all":
                    out["named_in"].add("energy")
            elif mark == "out":
                out["fees_out"] = True
    else:
        labels = [(t["s"], t["e"]) for t in tokens if t["used"]]
        for pat in _TEXT_ON_TOP:
            said = "strong" if pat is not _TEXT_ON_TOP[-1] else "weak" if monthly else "loose"
            pos = 0
            while m := pat.search(f, pos):
                es, ee = m.span("e")
                pos = ee        # the next search may begin inside this match: "energie a služby, elektroměr bude přepsán"
                if any(s <= es < e for s, e in claimed) or _NOT.search(m.group(0)):
                    continue
                if "gap" in m.groupdict() and _WITHIN.search(m.group("gap")):
                    continue    # "elektřina a voda jsou v ceně, internet si hradí nájemce"
                found = set()
                for w in re.finditer(_E_ANY, f[es:ee]):
                    ws, we = es + w.start(), es + w.end()
                    if any(s < we and ws < e for s, e in labels):
                        continue        # this word already says what an amount is for
                    word = w.group(0)
                    found.add("el" if re.fullmatch(_E_EL, word) else "gas" if re.fullmatch(_E_GAS, word) else "energy")
                if found:
                    out["soft" if _OFFER.search(f, max(0, m.start() - 40), m.start()) else said] |= found
                    out["top_spots"].append((m.start(), m.end(), found, said))
                    pos = m.end()
        for a in monthly:
            for s, e, found, how in out["top_spots"]:
                gap = a["s"] - e
                if how != "strong" or gap < 0 or any(e <= b["s"] < a["s"] for b in monthly):
                    continue
                if a["kinds"] & ENERGY and a["kinds"] <= ENERGY | {"fee"} and gap <= 160:
                    a["kinds"] |= found     # "... Za obě energie platil předchozí nájemce 2 500 Kč měsíčně"
                elif a["kinds"] == {"fee"} and gap <= 60 and not any(e <= p < a["s"] for p in hard):
                    a["kinds"] |= found     # "..., současné náklady jsou 3 000 Kč měsíčně"
        for m in filter(None, (_TEXT_INCLUDED.search(f), _TEXT_INCLUDED2.search(f))):
            out["fees_in"] = True
            what = m.group("what")
            out["named_in"] |= {k for k, pat in (("energy", r"energi|inkas"), ("el", r"elektrin"), ("gas", r"plyn")) if re.search(pat, what)}
            out["spots"].append((m.start(), m.end()))
            # "nájemné činí 25 000 Kč včetně energií a služeb" under a headline price of 20 000: the 25 000 is the total
            for a in amounts:
                inside = m.start() <= a["s"] and a["e"] <= m.start("what")
                behind = m.end() <= a["s"] <= m.end() + 30 and re.fullmatch(r"\s*(?:cini|je|jsou|:|=|-|–)?\s*", f[m.end():a["s"]])
                if inside or behind:
                    # the amount is the price with everything in it, never one more fee
                    out["monthly"] = monthly = [b for b in monthly if b is not a]
                    out["rents"] = [v for v in out["rents"] if v != a["value"]]
                    if rent and rent < a["value"] <= rent + FEE_MAX:
                        out["total_said"] = a["value"]
        out["spots"] = [(b["s"], b["e"]) for b in monthly] + [x for x in out["spots"] if not any(x == (b["s"], b["e"]) for b in amounts)]
    return out


def _same(a, b):
    """Two equal amounts are one payment told twice when their words agree: the same word in both, one of them only
    a general word ("zálohy", "inkaso"), or "energie" beside a kind of energy. "elektřina 1 000, plyn 1 000" are two."""
    general = {"fee", "all"}
    return bool((a & b) - general) or a <= general or b <= general or ("energy" in a and b & (ENERGY | {"all"})) or ("energy" in b and a & (ENERGY | {"all"}))


def _sum(monthly, people):
    """One monthly figure for a household of this size, from the amounts of one field.

    Returns (figure, what it is said to be for, the household size it stands for when the advert charges by the person).
    """
    items = []
    for a in monthly:
        twin = next((b for b in items if b["value"] == a["value"] and b["who"] == a["who"] and _same(a["kinds"], b["kinds"])), None)
        if twin:
            twin["kinds"] |= a["kinds"]    # the same line twice: adverts repeat themselves
        else:
            items.append(dict(a, kinds=set(a["kinds"])))
    # "zálohy 3 291 Kč (služby 811 + elektřina 980 + plyn 1 500)": the first is the total of the others
    plain = [a for a in items if not a["who"]]
    for a in plain:
        parts = [b for b in plain if b is not a]
        if len(parts) >= 2 and sum(b["value"] for b in parts) == a["value"]:
            a["kinds"] = a["kinds"].union(*[b["kinds"] for b in parts])
            items = [b for b in items if not any(b is p for p in parts)]
            break
    # "Celkem zálohy: 3 507 Kč": the advert's own total stands for the lines it adds up
    whole = [a for a in items if a.get("whole") and not a["who"]]
    if whole:
        last = whole[-1]
        lines = [b for b in items if not b.get("whole") and b["s"] < last["s"]]     # what it adds up comes before it
        if _sum(lines, people)[0] <= last["value"]:
            last["kinds"] = last["kinds"].union(*[b["kinds"] for b in lines])
            items = [b for b in items if b is last or (not b.get("whole") and b["s"] > last["s"])]
        else:
            items = [b for b in items if not b.get("whole")]
    by = {k: [a for a in items if (a["who"] or (None,))[0] == k] for k in (None, "for", "rate", "extra")}
    total, stands_for = sum(a["value"] for a in by[None]), None
    sizes = sorted({a["who"][1] for a in by["for"]})
    exact = [a for a in by["for"] if a["who"][1] == people]
    if exact:
        # "3 000 Kč/1 os., 3 700 Kč/2 os.": the line for this household, whatever else is said per head
        total += sum(a["value"] for a in exact)
        stands_for = people
    elif by["extra"]:
        # "3 900 Kč for one person, each further person + 760 Kč"
        size = max([n for n in sizes if n <= people], default=sizes[0] if sizes else 1)
        total += sum(a["value"] for a in by["for"] if a["who"][1] == size) + sum(a["value"] for a in by["rate"])
        total += sum(a["value"] for a in by["extra"]) * max(0, people - size)
        stands_for = people
    elif by["rate"]:
        # "voda 300 Kč/os."; a line for another household size beside it only spells the rate out
        total += sum(a["value"] for a in by["rate"]) * people
        stands_for = people
    elif sizes:
        size = max([n for n in sizes if n <= people], default=sizes[0])
        for a in by["for"]:
            if a["who"][1] != size:
                continue
            # A small charge for one person (water, cleaning) is per head. A whole bill for one person
            # is kept as it is: a second person never doubles the heating.
            per_head = size == 1 and a["value"] < 1500
            total += a["value"] * (people if per_head else 1)
            stands_for = people if per_head else size
    kinds = set().union(*[a["kinds"] for a in items]) if items else set()
    return total, kinds, stands_for


_STOP = r"[.!?](?=\s+[" + UPPER + r"0-9„\"(])|[.!?]$|[\n•]|\s\*\s"


def _quote(text, spots, notes=(), limit=280):
    """The advert's own sentences around these places, to show beside the figure."""
    cuts = []
    for s, e in sorted(spots):
        lead = text[max(0, s - 120):s]
        ends = [m.end() for m in re.finditer(_STOP, lead)]
        if ends or len(lead) < 120:
            lo, open_ = s - len(lead) + (ends[-1] if ends else 0), False
        else:
            lo, open_ = s - len(lead) + lead.find(" ") + 1, True       # no sentence start in reach: begin at a word
        tail = text[e:e + 120]
        m = re.search(_STOP, tail)
        if m or len(tail) < 120:
            hi, more = e + ((m.start() + 1 if m.group(0)[0] in ".!?" else m.start()) if m else len(tail)), False
        else:
            hi, more = e + tail.rfind(" "), True
        if cuts and lo <= cuts[-1][1]:
            cuts[-1][1], cuts[-1][2] = max(cuts[-1][1], hi), more
        else:
            cuts.append([lo, hi, more, open_])
    squash = lambda t: " ".join(t.split())
    known = [squash(n) for n in notes if n and len(n.strip()) >= 10]
    said = []
    for lo, hi, more, open_ in cuts:
        piece = squash(text[lo:hi]).strip(" -–*•:,;")
        if piece and not any(n in piece for n in known):
            said.append(("…" if open_ else "") + piece + ("…" if more else ""))
    said = " … ".join(said)
    return (said[:limit].rstrip() + "…" if len(said) > limit else said) or None


def per_person(figure, note, people=None):
    """A site's own figure, worked out for the household when its note says the figure is one person's share.

    Returns the figure for the household and the household size it then stands for (None when the note does
    not say): "300 Kč/osobu" beside 300 is 600 for two people; "za 2 osoby" leaves the figure as it is.
    """
    people = people or PEOPLE
    f = flat(note or "")
    priced = _scan(note, "about")["monthly"] if note and note.strip() else []
    if priced and not any(a["value"] == figure for a in priced):
        return figure, None         # the note prices something else, or the same thing for another household
    if _RATE.search(f) or _FOR_ONE.search(f):
        return figure * people, people
    if m := _FOR_N.search(f):
        return figure, _count(m.group(1) or m.group(2) or "2")
    return figure, None


def read(notes=(), text="", rent=None, people=None, stated=None, stated_energy=None, about=()):
    """The monthly payments on top of the rent, as far as the advert says.

    notes:   the site's own price notes, the most telling first
    about:   notes that describe the stated figure rather than add to the rent
    text:    the advert's running text
    stated:  a monthly figure the site holds in a field of its own, if it has one
    stated_energy: True when that figure is known to hold energy, False when it is known not to

    Returns a dict to put on the listing:
      fees, fees_known   the monthly figure (None when the advert gives none)
      energy_extra       what still comes on top of the figure with no amount: "electricity", "gas", "energy" (both,
                         or the advert just says energy) or "heating" (electricity that also heats the flat)
      energy_unsure      True when the figure is said to be for energy too, so that extra may already be inside it
      energy_in          True when the figure is said to hold energy
      fees_people        the household size the figure stands for, when the advert charges by the person
      fees_quote         the sentences of the text the reading rests on
      rent_in_text       the rent the text states when the headline price turns out to be that rent plus the fees
    """
    people = people or PEOPLE
    fields = [_scan(n, "note", rent) for n in notes if n and n.strip()] + [_scan(n, "about", rent) for n in about if n and n.strip()]
    body = _scan(text, "text", rent) if text else None
    every = fields + ([body] if body else [])
    fees, kinds, stands_for, source = None, set(), None, None
    used = []       # the fields the figure was taken from
    if stated:
        fees, source = int(stated), "stated"
        kinds = {"fee"} | (ENERGY if stated_energy else set())
    else:
        for fld in every:
            if fld["monthly"]:
                fees, kinds, stands_for = _sum(fld["monthly"], people)
                source = fld
                used.append(fld)
                break
    if fees is None:
        # "nájem 14 490 Kč, celkem 17 990 Kč měsíčně": the difference is the fees
        for fld in every:
            if fld["total_said"] and rent and rent < fld["total_said"] <= rent + FEE_MAX:
                fees, kinds, source = fld["total_said"] - rent, {"fee", "all"}, fld
                used.append(fld)
                break
    if fees is not None and not stated and fees > (rent or SUM_MAX):
        fees, kinds, stands_for, source, used = None, set(), None, None, []
    named_in = set().union(*[fld["named_in"] for fld in every]) if every else set()
    if fees is None and any(fld["fees_in"] for fld in every) and not any(fld["fees_out"] for fld in every):
        fees, source = 0, "included"
        used += [fld for fld in every if fld["fees_in"]]
    known = fees is not None
    # The same bill is often told twice, and the second telling says more: what the figure is for, or the
    # energy the first one left out.
    first = source["monthly"] if isinstance(source, dict) else []
    for fld in every if (known and fees) else []:
        if fld is source or not fld["monthly"]:
            continue
        total, said, size = _sum(fld["monthly"], people)
        own = [a for a in fld["monthly"] if a["kinds"] - {"fee"} and a["kinds"] <= ENERGY | {"fee"} and (a["who"] or ("for",))[0] == "for"]   # priced energy
        rest = _sum([a for a in fld["monthly"] if not any(a is b for b in own)], people)[0]
        if total == fees:
            kinds |= said                           # the same figure again, in more words
        elif own and rest == fees:
            fees, kinds, stands_for = total, kinds | said, stands_for or size      # the same figure, and the energy beside it
            used.append(fld)
        else:
            for a in own:
                if any(b["value"] == a["value"] and (b["kinds"] <= {"fee"} or b["kinds"] & (ENERGY | {"all"})) for b in first):
                    kinds |= a["kinds"]             # one line of the figure, named more exactly
                elif kinds & ({"energy", "all"} | a["kinds"]):
                    kinds |= a["kinds"]             # the figure already says it holds energy: this is that energy
                elif fld["mode"] != "text" or fld["strong"]:
                    fees += _sum([a], people)[0]    # priced apart and left out of the figure
                    kinds |= a["kinds"]
                    used.append(fld)
    extra, top, plain, firm = None, set(), set(), False
    if known:
        held = kinds | named_in
        names_it = bool(kinds & REAL) or (stated and stated_energy is False) or source == "included"
        for fld in every:
            own = fld is source
            for kind in ENERGY:
                specific = {kind} if kind != "energy" else ENERGY
                if kind in fld["strong"] and not (kinds & specific):
                    # Said in so many words. Beside a bare figure from another field ("+ energie dle spotřeby",
                    # monthly costs 4 000) the figure is taken to be that energy.
                    if kind != "energy" or own or names_it:
                        top.add(kind)
                        firm = True
                        plain |= {kind} if fld["mode"] != "text" else set()
                elif kind in fld["soft"] and not (kinds & specific):
                    if kind != "energy" or own or names_it:
                        top.add(kind)
                elif kind in fld["weak"] and not (held & (specific | {"all"})):
                    top.add(kind)
                    plain.add(kind)
                elif kind in fld["loose"] and names_it and not (held & (specific | {"all"})):
                    top.add(kind)
                    plain.add(kind)
        if "energy" in top or {"el", "gas"} <= top:
            extra = "energy"
        elif "gas" in top:
            extra = "gas"
        elif "el" in top:
            extra = "heating" if _EL_HEAT.search(flat(" ".join([*notes, *about, text or ""]))) else "electricity"
    spots = []
    if body and text:
        if any(body is fld for fld in used):
            spots += body["spots"]
        spots += [(s, e) for s, e, found, how in body["top_spots"] if found & top]
    # "Nájemné 22 000 Kč, zálohy 3 794 Kč" under a headline price of 25 794: the headline already holds the fees
    named = [v for fld in every for v in fld["rents"]]
    said = next((v for v in named if known and fees and v + fees == rent), None) if rent else next(iter(named), None)
    return {
        "fees": fees,
        "fees_known": known,
        "energy_extra": extra,
        # A price note that lists it as one more "+" is plain. A sentence in the text beside a figure "for services
        # and energy" is not: the figure may be meant to hold it. Whoever adds the total up decides by its size.
        "energy_unsure": True if (extra and not plain and (kinds & {"energy", "all"} or not firm)) else None,
        "energy_in": True if (known and not extra and ((kinds | named_in) & (ENERGY | {"all"}))) else None,
        "fees_people": stands_for if known else None,
        "fees_quote": _quote(text, spots, [*notes, *about]) if spots else None,
        "rent_in_text": said,
    }
