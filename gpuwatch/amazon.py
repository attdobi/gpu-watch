"""Observation-only Amazon US search prices. Search cards do not prove seller or delivery."""
import html
import re

from .policy import model_for
from .systems import GB10

SEARCH = "https://www.amazon.com/s?k={}&i=computers"
QUERIES = ("rtx+5090", "dgx+spark+128gb", "rtx+pro+6000+blackwell", "mac+studio+128gb", "mac+studio+512gb+unified",
           "rtx+6000+ada", "rtx+a6000", "nvidia+gb10+128gb",
           "rtx+pro+5000+blackwell", "rtx+pro+5500+blackwell",
           "radeon+ai+pro+32gb", "radeon+pro+w7800", "radeon+pro+w7900",
           "mac+studio+m5+ultra+8tb")

_CARD = re.compile(r'<div\b[^>]*\bdata-component-type="s-search-result"[^>]*>', re.I)
_PRICE = re.compile(
    r'<span\b[^>]*\bclass="a-price"[^>]*>\s*<span class="a-offscreen">'
    r'\$((?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)\.\d{2})</span>', re.I)
_EXCLUDE = re.compile(
    r"\b(?:laptop|mobile|notebook|server|desktop pc|gaming pc|prebuilt|tower|intel core|ryzen|windows|"
    r"ssd|external gpu|egpu|ai box|water ?block|backplate|replacement|thermal pad|bundle|"
    r"used|renewed|open box|refurbished|bracket|adapter|enclosure|cooler for|cable for|"
    r"compatible with|fits|for (?:nvidia |geforce )*rtx)\b", re.I)


def _standalone(title):
    if re.search(r"\b(?:dgx spark|gb10)\b", title, re.I):
        return model_for(title) in GB10
    if re.search(r"\bMac Studio\b", title, re.I):
        return bool((model_for(title) or "").startswith("Mac Studio")
                    and not re.search(r"\b(?:case|dock|mount|for (?:apple )?mac|compatible|stand|cover|hub|"
                                      r"enclosure|expansion|caddy|upgrade)\b", title, re.I))
    if _EXCLUDE.search(title) or not re.search(r"\b(?:graphics? card|video card|gpu)\b", title, re.I):
        return False
    if "radeon" in title.lower():
        return (model_for(title) or "").startswith("Radeon")
    if model_for(title) in ("RTX A6000", "RTX 6000 Ada"):
        return True
    if re.search(r"\bRTX\s*5090\b", title, re.I):
        return bool(re.search(r"\b32\s*GB?\b", title, re.I))
    model = re.search(r"\bRTX\s*PRO\s*(5000|5500|6000)\b", title, re.I)
    if not model or not re.search(r"\bBlackwell\b", title, re.I):
        return False
    capacity = {"5000": "(?:48|72)", "5500": "84", "6000": "96"}[model[1]]
    if model[1] == "6000" and not re.search(r"\b(?:workstation|max[- ]?q)\b", title, re.I):
        return False
    return bool(re.search(rf"\b{capacity}\s*GB?\b", title, re.I))


def _parse(page):
    cards = list(_CARD.finditer(page))
    if not cards:
        raise ValueError("no retail result cards returned")
    for i, card in enumerate(cards):
        asin = re.search(r'\bdata-asin="([A-Z0-9]{10})"', card[0])
        result = page[card.end():cards[i + 1].start() if i + 1 < len(cards) else None]
        heading = re.search(r'<h2\b[^>]*\baria-label="([^"]+)"', result, re.I)
        if not asin or not heading:
            continue
        title = " ".join(html.unescape(heading[1]).split()).removeprefix("Sponsored Ad - ")
        if not _standalone(title):
            continue
        prices = _PRICE.findall(result)
        if len(prices) != 1 or re.search(r"(?:/mo\b|per month|installments|monthly payments)", result, re.I):
            continue
        yield dict(title=title, seller="Amazon US (seller unverified)", url="https://www.amazon.com/dp/" + asin[1],
                   price=float(prices[0].replace(",", "")), in_stock=False, stock_known=False,
                   delivery="", condition="")


def scan(fetch):
    rows, issues = {}, []
    for query in QUERIES:
        try:
            for row in _parse(fetch(SEARCH.format(query))):
                rows.setdefault(row["url"], row)
        except Exception as error:
            issues.append(f"Amazon US {query.replace('+', ' ')}: {error}")
            if getattr(error, "code", None) in (403, 429, 503) or isinstance(error, OSError):
                break
    if rows:
        issues.append("Amazon US: search prices only. Seller, condition, inventory and delivery unverified. No alerts.")
    return list(rows.values()), issues
