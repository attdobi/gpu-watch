"""Read standalone 6000-series card offers by exact US retailer and manufacturer SKU."""
from concurrent.futures import ThreadPoolExecutor
import re

from .config import POSTAL_CODE
from .nvidia import EXCLUDED, TECH, TECH_ROOT, _clean, _product

# B&H product links are for manual checks only. The PNY Workstation page redirects
# to Max-Q, so use NVIDIA's own Workstation card for this configuration.
_BH = "https://www.bhphotovideo.com/c/product/"
BH = {
    ("RTX PRO 6000", 96, "Workstation"):
        _BH + "1895402-REG/nvidia_900_5g144_2200_000_rtx_pro_6000_blackwell.html",
    ("RTX PRO 6000", 96, "Max-Q"):
        _BH + "1898469-REG/pny_vcnrtxpro6000bq_pb_nvidia_rtx_pro_6000.html",
    ("RTX 6000 Ada", 48, ""):
        _BH + "1753962-REG/pny_vcnrtx6000ada_pb_rtx_6000_ada_generation.html",
    ("RTX A6000", 48, ""):
        _BH + "1607840-REG/pny_technologies_vcnrtxa6000_pb_nvidia_rtx_a6000_graphic.html",
}

WORKSTATION = "VCNRTXPRO6000B-PB"
MAX_Q = "VCNRTXPRO6000BQ-PB"
CDW = {
    WORKSTATION: "https://www.cdw.com/product/nvidia-rtx-pro-6000-blackwell-workstation-edition/8326705",
    MAX_Q: "https://www.cdw.com/product/nvidia-rtx-pro-6000-blackwell-max-q-workstation-edition/8326706",
}
TECH_CARDS = {
    WORKSTATION: TECH_ROOT + "pny-nvidia-rtx-8482-pro-6000-graphic-card/vcnrtxpro6000b-pb",
    MAX_Q: TECH_ROOT + "pny-nvidia-rtx-8482-pro-6000-graphic-card/vcnrtxpro6000bq-pb",
    "900-5G133-2550-800": TECH_ROOT + "nvidia-nvidia-quadro-rtx-6000-ada-graphic-card/900-5g133-2550-800",
    "9X3E1AA": TECH_ROOT + "hp-nvidia-rtx-6000-ada-graphic-card/9x3e1aa",
    "4X61L84590": TECH_ROOT + "lenovo-nvidia-rtx-6000-ada-graphic-card/4x61l84590",
}


def _board(sku):
    edition = "Max-Q " if sku == MAX_Q else ""
    return f"NVIDIA RTX PRO 6000 Blackwell {edition}Workstation Edition"


def _price(raw, label):
    if not re.fullmatch(r"[1-9]\d{0,6}(?:\.\d{1,2})?", str(raw)) or label != f"${float(raw):,.2f}":
        raise ValueError("missing or inconsistent selling price")
    return float(raw)


def _cdw(page, sku):
    url = CDW[sku]
    names = [_clean(x).replace("Max Q", "Max-Q") for x in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)]
    if (names != [_board(sku)] or 'data-is-current-tenant-cdwus="true"' not in page
            or 'data-isDiscontinued="false"' not in page
            or re.findall(r'<meta property="og:url" content="([^"]+)"', page) != [url]
            or re.findall(r'itemprop="mpn">([^<]+)<', page) != [sku]
            or re.findall(r'itemprop="sku">([^<]+)<', page) != [url.rsplit("/", 1)[1]]
            or not re.search(r"\b96\s*GB GDDR7\b", page, re.I)):
        raise ValueError("missing or mismatched US board, MPN or product ID")

    # The sticky header and main offer repeat the same actual selling price.
    # List prices, savings and installment amounts have different markup.
    selected = re.findall(r'<span class="price-type-selected"[^>]*data-priceValue="([^"]+)">([^<]+)</span>', page)
    prices = {_price(amount, label) for amount, label in selected}
    if len(prices) != 1 or page.count('class="price-type-selected"') != len(selected):
        raise ValueError("ambiguous CDW selling price")
    status = re.findall(r'data-stockstatus="([^"]+)"', page)
    header = re.findall(r'id="StickyHeaderStockStatus"[^>]+value="([^"]+)"', page)
    # CDW enables Add to Cart for backorders and shows a default ZIP in its
    # inventory widget. Neither confirms delivery to the monitored location.
    available = status == header == ["In Stock"] and "ship once it is in stock" not in page.lower()
    unavailable = status == header and status in (["Item Backordered"], ["Out of Stock"])
    return dict(title=f"PNY {_board(sku)} 96GB GDDR7 ({sku})", seller="CDW", url=url,
                price=prices.pop(), stock_known=available or unavailable, in_stock=available,
                condition="", delivery="")


def _tech(page, sku):
    url = TECH_CARDS[sku]
    product, offer = _product(page, url)
    name = _clean(product["name"])
    titles = [_clean(x) for x in re.findall(r"<h1\b[^>]*>(.*?)</h1>", page, re.S)]
    if (product.get("url") != url or product.get("sku") != sku or product.get("mpn") != sku
            or len(re.findall(r'"@type"\s*:\s*"Product"', page)) != 1
            or titles != [name.removesuffix(" - " + sku)]
            or EXCLUDED.search(name) or re.search(r"\b(?:system|tower|bracket|adapter|replacement|for|backorder)\b", name, re.I)
            or not offer.get("itemCondition", "").endswith("/NewCondition")
            or offer.get("seller", {}).get("name", TECH) != TECH):
        raise ValueError("unverified new card, seller or SKU")

    # Tech-America shortens both 96 GB cards to the same product name.
    # Only the full manufacturer part number distinguishes the two editions.
    if sku in CDW:
        prefix = "PNY NVIDIA RTX PRO 6000 Graphic Card - 96 GB GDDR7"
        title, size = "PNY " + _board(sku) + " 96GB GDDR7", "96"
    else:
        prefix = r"(?:NVIDIA NVIDIA Quadro|HP NVIDIA|Lenovo NVIDIA) RTX 6000 Ada Graphic Card - 48 GB"
        title, size = name.split()[0] + " RTX 6000 Ada 48GB GDDR6", "48"
    if (not re.match(prefix + r"\b", name) or set(re.findall(r"\b(\d+)\s*GB\b", name, re.I)) != {size}
            or re.search(r"\bmax[- ]?q\b", name, re.I) and sku != MAX_Q):
        raise ValueError("wrong graphics card or capacity")

    # The generic in_stock meta tag persists on sold-out pages. Read the visible
    # stock message next to the price and cross-check the product's own offer.
    labels = re.findall(r'<p\b[^>]*>(\$[\d,.]+)</p>\s*<p class="ItemNav-InStock[^"]*">([^<]+)</p>', page)
    if len(labels) != 1:
        raise ValueError("missing or ambiguous price and stock label")
    price = _price(offer["price"], labels[0][0])
    state = offer.get("availability", "").rsplit("/", 1)[-1]
    label = _clean(labels[0][1]).lower()
    available = state == "InStock" and label == "in stock & ready to ship"
    unavailable = state == "OutOfStock" and label == "out of stock"
    shipping = offer.get("shippingDetails", {})
    region = shipping.get("shippingDestination", {})
    delivery = ""
    if (available and POSTAL_CODE and shipping.get("doesNotShip") is not True
            and region.get("addressCountry") == "US" and region.get("postalCode") == POSTAL_CODE):
        delivery = f"Shipping to {POSTAL_CODE}"
    return dict(title=f"{title} ({sku})", seller=TECH, url=url, price=price, condition="new",
                in_stock=available, stock_known=available or unavailable, delivery=delivery)


def _scan_store(fetch, seller, cards, parse):
    rows, issues = [], []
    for sku, url in cards.items():
        try:
            page = fetch(url)
        except Exception as error:
            issues.append(f"{seller} {sku}: {error}. Remaining checks for this source skipped.")
            break
        try:
            rows.append(parse(page, sku))
        except (AttributeError, KeyError, ValueError, TypeError) as error:
            issues.append(f"{seller} {sku}: {error}")
    return rows, issues


def scan(fetch):
    with ThreadPoolExecutor(2) as pool:
        cdw = pool.submit(_scan_store, fetch, "CDW", CDW, _cdw)
        rows, issues = _scan_store(fetch, TECH, TECH_CARDS, _tech)
        extra, notes = cdw.result()
    return rows + extra, issues + notes
