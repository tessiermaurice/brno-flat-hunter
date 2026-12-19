import re
import unicodedata

LAYOUT_RE = re.compile(r"\b([1-6])\s*\+\s*(kk|1)\b", re.I)
AREA_RE = re.compile(r"(\d{2,3}(?:[.,]\d)?)\s*(?:m2|m²|m\^2|metr)", re.I)
NUM = r"(\d{1,2}[ \u00a0.]?\d{3})"
FEES_RE = re.compile(
    r"(?:poplat\w*|služb\w*|zálohy na|záloha na|energi\w*|inkas\w*)[^0-9]{0,40}" + NUM,
    re.I,
)
FEES_INCLUDED_RE = re.compile(
    r"(včetně|vč\.?|vc\.?|i s)\s+(všech\s+)?(poplatk|energi|služeb|inkas)", re.I
)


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


def parse_fees(text):
    """Monthly fees stated in free text.

    Returns (amount, known). known=False means the text says nothing usable,
    so the caller must estimate. "Including all fees" returns (0, True).
    """
    text = text or ""
    amounts = [int(re.sub(r"\D", "", m.group(1))) for m in FEES_RE.finditer(text)]
    amounts = [a for a in amounts if 300 <= a <= 9000]
    if amounts:
        # "služby 2 500, zálohy na energie 1 500" are two parts of one bill.
        return min(sum(dict.fromkeys(amounts)), 9000), True
    if FEES_INCLUDED_RE.search(text):
        return 0, True
    return None, False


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
