"""Manufacturer prices in the US. A catalog price never proves local availability."""
from concurrent.futures import ThreadPoolExecutor
from html import unescape
import json
import math
import re

from .policy import memory, model_for

_STORE = "https://marketplace.nvidia.com/en-us/"
_PRO = _STORE + "enterprise/laptops-workstations/"
_PNY = "https://www.pny.com/"
# URL -> (manufacturer part number, exact product name with memory)
_MARKET = {
    _STORE + "consumer/graphics-cards/nvidia-geforce-rtx-5090/":
        ("NVGFT590", "NVIDIA GeForce RTX 5090 32GB"),
    _PRO + "nvidia-rtx-pro-5000-blackwell/":
        ("9005G1532550SCS", "NVIDIA RTX PRO 5000 Blackwell 48GB"),
    _PRO + "nvidia-rtx-pro-6000-blackwell-workstation-edition/":
        ("900-5G144-2500-000", "NVIDIA RTX PRO 6000 Blackwell Workstation Edition 96GB"),
    _PRO + "nvidia-rtx-pro-6000-blackwell-max-q-workstation-edition/":
        ("900-5G153-2500-000", "NVIDIA RTX PRO 6000 Blackwell Max-Q Workstation Edition 96GB"),
    _PRO + "pny-rtx-pro-5000-blackwell/":
        ("VCNRTXPRO5000B-PB", "PNY RTX PRO 5000 Blackwell 48GB"),
    _PRO + "pny-rtx-pro-5000-72gb-blackwell/":
        ("VCNRTXPRO5000B72-PB", "PNY RTX PRO 5000 72GB Blackwell"),
    _PRO + "pny-rtx-pro-6000-blackwell-workstation-edition/":
        ("VCNRTXPRO6000B-PB", "PNY RTX PRO 6000 Blackwell Workstation Edition 96GB"),
}
_PNY_PAGES = {
    ("RTX 5090", 32): "geforce-rtx-5090-models",
    ("RTX PRO 5000", 48): "nvidia-rtx-pro-5000-blackwell",
    ("RTX PRO 5000", 72): "nvidia-rtx-pro-5000-72gb-blackwell",
    ("RTX PRO 5500", 84): "nvidia-rtx-pro-5500-blackwell",
    ("RTX PRO 6000", 96): "nvidia-rtx-pro-6000-blackwell-ws",
}
DIRECT_LINKS = {key: {"PNY": _PNY + slug} for key, slug in _PNY_PAGES.items()}
for _url, (_, _name) in _MARKET.items():
    DIRECT_LINKS[model_for(_name), memory(_name)].setdefault("NVIDIA", _url)

# Historical observations from the linked US product pages, separate from scan(),
# with no inventory signal. A PNY board sold through NVIDIA belongs to that marketplace.
_OBSERVED = {
    "NVGFT590": 1999.00,
    "9005G1532550SCS": 8600.00,
    "900-5G144-2500-000": 16000.00,
    "900-5G153-2500-000": 16000.00,
    "VCNRTXPRO5000B-PB": 7879.99,
    "VCNRTXPRO5000B72-PB": 8427.99,
    "VCNRTXPRO6000B-PB": 14079.99,
}
REFERENCE_ROWS = [
    dict(title=title, seller="NVIDIA", price=_OBSERVED[mpn], url=url, observed="2026-12-22")
    for url, (mpn, title) in _MARKET.items() if mpn in _OBSERVED
]


def _row(seller, url, title, price):
    if not math.isfinite(price) or price <= 0:
        raise ValueError("invalid price")
    return dict(title=title, seller=seller, price=price, url=url, stock_known=False,
                in_stock=False, condition="", delivery="")


def _marketplace(page, url):
    """Match the exact part, GPU memory and a single selling price on a US SKU page."""
    mpn, title = _MARKET[url]
    page = re.sub(r"<(script|style|noscript|template)\b[^>]*>.*?</\1>", " ", page, flags=re.I | re.S)
    text = " ".join(unescape(re.sub(r"<[^>]+>", " ", page)).split())
    text = re.split(r"\b(?:similar products|buy from partners|resources and trainings)\b", text, maxsplit=1, flags=re.I)[0]
    expected = re.sub(r"\s+\d+GB$", "", title)
    if (expected.casefold() not in text.casefold()
            or re.findall(r"\bMPN\s*:\s*([\w-]+)", text, re.I) != [mpn]
            or set(re.findall(r"\bMemory Size\s*:\s*(\d+)\s*GB\b", text, re.I)) != {str(memory(title))}):
        raise ValueError("unverified model, part number or memory")
    if re.search(r"\b(?:MSRP|monthly|per month|from \$|save|discount|refurbished|used|open box|"
                 r"starting at|reseller|quote|financing|CAD|AUD)\b|/mo\b", text, re.I):
        raise ValueError("ambiguous price or condition")
    amounts = re.findall(r"\$\s*((?:[1-9]\d{0,2}(?:,\d{3})+|[1-9]\d*)\.\d{2})(?![\d,.])", text)
    if len(set(amounts)) != 1 or len(amounts) != text.count("$"):
        raise ValueError("no unambiguous USD product price")
    return _row("NVIDIA", url, title, float(amounts[0].replace(",", "")))


def _pny(page, url, key):
    """PNY usually points to resellers. Only accept an actual PNY USD offer."""
    offers = []
    for raw in re.findall(r"""<script\b[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>""",
                          page, re.S | re.I):
        product = json.loads(raw)
        if not isinstance(product, dict) or product.get("@type") != "Product":
            continue
        name = product.get("name", "")
        offer = product.get("offers")
        if ((model_for(name), memory(name)) != key or not isinstance(offer, dict)
                or offer.get("@type") != "Offer" or offer.get("priceCurrency") != "USD"
                or offer.get("url") != url or offer.get("seller", {}).get("name") not in ("PNY", "PNY Technologies")
                or offer.get("itemCondition", "").rsplit("/", 1)[-1] != "NewCondition"):
            continue
        offers.append(_row("PNY", url, name, float(offer["price"])))
    if len(offers) != 1:
        raise ValueError("no unique PNY direct USD offer")
    return offers[0]


def _scan_store(fetch, seller, products):
    rows, issues = [], []
    for url, key in products:
        try:
            page = fetch(url)
        except Exception as error:
            issues.append(f"{seller}: {error}. Remaining checks for this store skipped.")
            break
        try:
            rows.append(_marketplace(page, url) if seller == "NVIDIA" else _pny(page, url, key))
        except (TypeError, ValueError, AttributeError, KeyError) as error:
            issues.append(f"{seller} {url.rstrip('/').rsplit('/', 1)[-1]}: {error}")
    return rows, issues


def scan(fetch):
    pny = [(_PNY + slug, key) for key, slug in _PNY_PAGES.items()]
    pny.append((_PNY + "nvidia-rtx-pro-6000-blackwell-max-q", ("RTX PRO 6000", 96)))
    with ThreadPoolExecutor(2) as pool:
        nvidia = pool.submit(_scan_store, fetch, "NVIDIA", _MARKET.items())
        rows, notes = _scan_store(fetch, "PNY", pny)
        market, issues = nvidia.result()
    return market + rows, issues + notes
