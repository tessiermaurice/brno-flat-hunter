"""What an agency charges the tenant for the let, read three ways, best first:

1. the site's own field (sreality "commission", "tenant_not_pay_commission"; ulovdomov "isNoCommission");
2. the advert's words: "provize RK: 21 000 Kč + 21 % DPH", "provize 1 nájem + DPH", "bez provize";
3. neither says a figure: an agency flat is taken to cost about one month's rent plus VAT, the usual fee,
   and the page says it is an estimate.

The readers store what the advert says (read); the fee in crowns is worked out when the page is built (fee),
because a fee told in months follows the rent.
"""
import re

from .text import fold

VAT = 1.21

_KEY = re.compile(r"proviz\w*|commission|"
                  r"odmen\w* (?:pro |za )?(?:rk|realitn\w*|kancelar\w*|makler\w*|zprostredk\w*)|"
                  r"zprostredkovatelsk\w* (?:odmen|poplat|proviz)\w*|"
                  r"poplat\w* (?:pro |za )?(?:rk\b|realitn\w* kancelar\w*|zprostredkovan\w*)")
# "No fee", in the fee's own clause only: "Byt bez balkonu. Provize 15 000 Kč" and "bez poplatků, + provize RK" have one.
_NONE_BEFORE = re.compile(r"(?:\b(?:bez(?! dph)|zadn\w*|vcetne|vc\.|no|ani)\s+|"
                          r"\b(?:neplati\w*|nehradi\w*|neuctuj\w*)\s+(?:\w+\s+){0,2}|\busetri\w*\s+(?:\S+\s+){0,4}|"
                          r"\b(?:pronajimatel|majitel)\w*\s+(?:\w+\s+)?(?:hradi|plati|zaplati|uhradi)\s+(?:\w+\s+)?)$")
_NONE_AFTER = re.compile(r"^\W*(?:(?:pro |za )?(?:rk|realitn\w* kancelar\w*)\W*)?(?:0(?![,.]\d)\b|0,-|ne\b|neni|zadn|nepla|nehrad|zdarma|neuctuj|"
                         r"se neplati|ani|(?:\w+\s+){0,2}(?:hradi|plati|zaplati|uhradi)\s+(?:pronajimatel|majitel))")
_MONEY = re.compile(r"(?<![\d.,])(\d{1,3}(?:[  .,]\d{3})+(?!,\d)|\d{4,6}|\d{1,3}(?:,\d)?\s*tis\w*\.?)(?:,-+)?(\s*(?:kc|czk|,-))?(?![\d%])(?!\s*(?:eur|€))")
_SHARE = re.compile(r"\b(\d{1,3})\s*%\s*(?:z\s+|ze\s+)?(rocn\w*\s+|mesicn\w*\s+)?(?:najm|najem|najemn)\w*|"
                    r"\b(?:1/2|pul|polovic\w*|polovin\w*)\s+(?:\w+\s+)?(?:najm|najem|najemn)\w*")
_MONTHS = re.compile(r"(?:\b(\d(?:[,.]5)?|jedn\w*|dv\w*|one|two)\s*(?:x\s*|krat\s+|\s))?(?:mesicn\w*\s+|mes\.\s+|month'?s?\s+)?(?:najm|najem(?!c|n?ik)|platb|naj\.|rent)\w*")
_WORDS = {"jedn": 1, "one": 1, "dv": 2, "two": 2}
_STOP = re.compile(r";|\n|\)|\s\(|, (?!\d)|(?<!\bvc)(?<!\bcca)(?<!\bmes)\.\s|(?:^|\s)[-–]\s(?!\d)|\s\+(?!\s*(?:\d+\s*%|dph))")
_CLAUSE = re.compile(r"[.;!?\n(]|, |\s[-–]\s")


def _months(word):
    if not word:
        return 1
    for k, v in _WORDS.items():
        if word.startswith(k):
            return v
    return float(word.replace(",", "."))


def read(text="", stated=None, none=False):
    """What the advert says about the agency fee, as fields to store with it."""
    out = {"agency_fee": None, "agency_fee_months": None, "agency_fee_vat": False, "agency_fee_none": bool(none),
           "agency_fee_said": bool(none), "agency_fee_site": False, "agency_fee_quote": None}
    if none:
        return out
    if stated and stated >= 1000:
        out.update(agency_fee=int(stated), agency_fee_said=True, agency_fee_site=True)
    t = text or ""
    f = fold(t)
    same = len(f) == len(t)
    found = []   # (rank, start, fields, quote): a figure beats "no fee", which beats a bare "+ provize RK"
    for m in _KEY.finditer(f):
        window = f[max(0, m.start() - 60):m.start()]
        cuts = list(_CLAUSE.finditer(window))
        before = window[cuts[-1].end():] if cuts else window          # the fee's own clause, up to the fee word
        if not cuts and m.start() > 60:
            word = re.search(r"(?<=\s)[^\W\d]", before)
            before = before[word.start():] if word else ""            # never start inside a word or a number
        # "Provize:\n1 nájem": after a colon the figure may be on the next line; "+ provize\n+ zálohy 3 718" is another line
        lead = re.match(r"[ \t]*(?::[ \t]*(?:\r?\n[ \t]*)?)?", f[m.end():m.end() + 20]).end()
        if "\n" in f[m.end():m.end() + lead] and re.match(r"\s*(?:kauce|vratn|mesicn|poplat|zaloh|najemn\w*\s*:|cena|energ|[^\W\d]+\s*:)", f[m.end() + lead:]):
            lead = re.match(r"[ \t]*:?", f[m.end():]).end()     # "Provize:\nKauce 30 000 Kč": that line is the deposit
        rest = f[m.end() + lead:m.end() + lead + 90]
        cut = _STOP.search(rest)      # the fee's own clause: "+ provize\n+ zálohy 3 718" puts no figure on the fee
        after = rest[:cut.start()] if cut else rest
        if re.match(r"\s*(?:rk\s*)?\(", after + rest[len(after):len(after) + 2]) or re.match(r"[^()]*\((?:\s*\+|[^)]*najm)", rest):
            after = rest[:rest.find(")")] if ")" in rest else after       # "Provize RK (1 nájem)", "18 000 Kč (+ DPH)"
        start = m.start() - len(before)
        quote = (t if same else f)[start:m.end() + lead + len(after)].strip(" :-,.!(\r\n\t")
        quote = re.sub(r"\s*\n\s*", " ", quote)
        if _NONE_BEFORE.search(before) or _NONE_AFTER.match(f[m.end():m.end() + lead] + after):
            found.append((1, m.start(), {"agency_fee_none": True}, quote))
            continue
        # "+ DPH", "plus DPH" or "bez DPH": VAT comes on top. "včetně 21% DPH": it is in already.
        vat = bool(re.search(r"(?:\+|plus)\s*(?:\d+\s*%\s*)?dph|bez dph", after)) and not re.search(r"\b(?:vcetne|vc\.|s)\s*(?:\d+\s*%\s*)?dph", after)
        share, money, months = _SHARE.search(after), _MONEY.search(after), _MONTHS.search(after)
        if share and (not money or share.start() < money.start()):
            part = int(share.group(1)) / 100 if share.group(1) else 0.5      # "50 % nájmu", "půl nájmu"
            found.append((3, m.start(), {"agency_fee_months": part * (12 if share.group(2) and share.group(2).startswith("rocn") else 1), "agency_fee_vat": vat}, quote))
            continue
        if money and (not months or money.start() < months.start()):
            raw = money.group(1)
            value = round(float(re.sub(r"[^\d,]", "", raw).replace(",", ".")) * 1000) if "tis" in raw else int(re.sub(r"\D", "", raw))
            year = not money.group(2) and "tis" not in raw and 1900 <= value <= 2100     # "splatná v roce 2027"
            if 1000 <= value <= 200000 and not year:
                found.append((3, m.start(), {"agency_fee": value, "agency_fee_vat": vat}, quote))
                continue
        if months and months.start() < 45:      # "provize realitní kanceláře činí jeden měsíční nájem"
            found.append((3, m.start(), {"agency_fee_months": _months(months.group(1)), "agency_fee_vat": vat}, quote))
            continue
        found.append((0, m.start(), {}, quote))
    if found:
        rank, _, fields, quote = max(found, key=lambda x: (x[0], -x[1]))
        out["agency_fee_said"] = True
        if not out["agency_fee_site"] or rank == 1:
            out.update(fields)
            if rank == 1:
                out.update(agency_fee=None, agency_fee_site=False)
        out["agency_fee_quote"] = quote[:140] or None
    return out


def fee(item):
    """(crowns, how) the tenant pays the agency once: how is "none", "site", "text", "estimate" or None."""
    rent = item.get("rent_in_text") or item.get("rent")
    if item.get("agency_fee_none"):
        return 0, "none"
    vat = VAT if item.get("agency_fee_vat") else 1
    if item.get("agency_fee"):
        return round(item["agency_fee"] * vat / 100) * 100, "site" if item.get("agency_fee_site") else "text"
    if item.get("agency_fee_months") and rent:
        return round(rent * item["agency_fee_months"] * vat / 100) * 100, "text"
    # An agency flat silent on the fee, or an advert that says a fee is due ("Provize: Ano") with no figure
    if (item.get("private") is False or (item.get("agency_fee_said") and item.get("private") is not None)) and rent:
        return round(rent * VAT / 100) * 100, "estimate"
    return None, None
