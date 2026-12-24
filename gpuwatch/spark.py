"""US DGX Spark and GB10 desktop offers. A price alone cannot establish fulfillment."""
from concurrent.futures import ThreadPoolExecutor
import html
import json
import math
import re
from urllib.parse import urljoin

from . import stores
from .config import POSTAL_CODE
from .nvidia import ASUS, TECH, TECH_ROOT, _product
from .systems import SPARK

CENTRAL = "Central Computers"
GX10 = "ASUS Ascent GX10"
ATOM = "Gigabyte AI TOP ATOM"
LINKS = {
    CENTRAL: stores.CENTRAL + "/catalogsearch/result/?q=dgx+spark",
    "NVIDIA": "https://marketplace.nvidia.com/en-us/enterprise/personal-ai-supercomputers/dgx-spark/",
    "Micro Center": "https://www.microcenter.com/product/699008/nvidia-dgx-spark?storeid=195",
    "Best Buy": "https://www.bestbuy.com/product/nvidia-dgx-spark/JXF2C4R2TS",
    "PNY": "https://www.pny.com/DGX-Spark",
    "B&H": "https://www.bhphotovideo.com/c/buy/pny-dgx-spark-ai/ci/62781",
    "Newegg": "https://www.newegg.com/pny-technologies-inc-dgx-personal-ai-computer-20-core-arm-"
              "10-cortex-x925-10-cortex-a725-arm-nvdgxspark-pb/p/N82E16856987001",
}

# One retail unit per part number. In particular, a 2 × 64GB kit isn't a 128GB system.
# Manufacturer part number -> system, SSD in TB, Central Computers retail SKU.
PARTS = {
    "NVDGXSPARK-PB": ("PNY " + SPARK, 4, "SYSNVIGXSPAR"),
    "940-54242-0000-000": (SPARK + " Founders Edition", 4, "SYSNVI54242R"),
    "GX10-GG0010BN": (GX10, 1, "SYSASUAGX10R"),
    "GX10-GG0020BN": (GX10, 2, "SYSASUAGX12R"),
    "GX10-GG0016BN": (GX10, 4, "SYSASUAGX14R"),
    "ATAGB10-9001": (ATOM, 4, "SYSGIGAGB12R"),
    "ATAGB10-9000": (ATOM, 4, "SYSGIGAGB14R"),
    "EdgeXpert11S": ("MSI EdgeXpert", 4, "SYSMSIEX11SR"),
}
ASUS_SKUS = {"90MS0371-M000H0": "GX10-GG0016BN", "90MS0371-M000M0": "GX10-GG0020BN"}
TECH_PAGES = {
    "GX10-GG0020BN": "asus-ascent-gx10-gg0020bn-desktop-ai-computer",
    "GX10-GG0016BN": "asus-ascent-gx10-gg0016bn-desktop-ai-computer",
    "ATAGB10-9001": "gigabyte-sy-atagb10-9001-arm-cortex-x925-128gb-4tb-blackwell-nvidia-dgx-retail",
    "ATAGB10-9000": "gigabyte-ai-top-atom-mini-desktop-pc-20-core-arm-10-cortex-x925-10-cortex-"
                    "a725-arm-128-gb-lpddr5x-nvidia-blackwell-architecture-gpu-4tb-nvme-m-2-pcie5-0-"
                    "wifi-7-bt-5-3-nvidia-dgx-os",
}
RETAIL_IDS = {"Micro Center": "904870", "Best Buy": "13156856", "Newegg": "N82E16856987001",
              "B&H": "PNNVDGXSPARK", "PNY": "NVDGXSPARK-PB"}
EXCLUDE = re.compile(r"\b(?:refurb\w*|renewed|open.box|pre.owned|used|bundle|kit|dual unit|"
                     r"\d+.pack|\d+x units|adapter|compatible|case|cable|replacement|for nvidia|"
                     r"rental|demo|empty box|box only|monthly)\b", re.I)


def _specs(name, tb=4):
    return (not EXCLUDE.search(name)
            and set(re.findall(r"\b(\d+)\s*GB\b", name, re.I)) == {"128"}
            and set(re.findall(r"\b(\d+)\s*TB\b", name, re.I)) == {str(tb)})


def _row(seller, url, amount, part):
    if type(amount) not in (str, float, int) or not math.isfinite(float(amount)) or float(amount) <= 0:
        raise ValueError("invalid USD price")
    model, tb, _ = PARTS[part]
    return dict(title=f"{model} GB10 128GB {tb}TB SSD ({part})", price=float(amount),
                seller=seller, url=url, condition="", in_stock=False, stock_known=False, delivery="")


def _products(page):
    for block in re.findall(r"""<script\b[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>""",
                            page, re.S | re.I):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        yield from stores._products(data)


def _pickup(row, card, detail, sku, name):
    # These are the store's new retail SKUs. Recheck identity, price and local
    # inventory on the product page before accepting any pickup location.
    products = [p for p in _products(detail) if p.get("sku") == sku]
    if len(products) != 1:
        raise ValueError("missing unique product page SKU")
    product = products[0]
    offer = product["offers"]
    if (stores._text(product["name"]) != name or offer["url"] != row["url"]
            or offer["priceCurrency"] != "USD" or float(offer["price"]) != row["price"]
            or not offer.get("itemCondition", "/NewCondition").endswith("/NewCondition")
            or offer.get("seller", {}).get("name", CENTRAL) != CENTRAL):
        raise ValueError("catalog and product offer disagree")
    stores._verify_central(row, card, lambda _: detail, False)
    common = sorted(set(stores._stores(card)).intersection(stores._stores(detail)))
    if row["in_stock"] and common and offer["availability"].endswith("/InStock"):
        row.update(delivery="Pickup in " + ", ".join(common), condition="new")
    else:
        row.update(stock_known=False, in_stock=False, delivery="")


def _central(fetch):
    page = fetch(LINKS[CENTRAL])
    rows, notes = [], []
    for card in page.split('<li class="item product product-item">')[1:]:
        card = card.partition("</ol>")[0]
        text = stores._text(card)
        ids = re.findall(r"\bModel:\s*(\S+) Item:\s*(\S+)", text)
        if len(ids) != 1 or ids[0][0] not in PARTS:
            continue
        part, sku = ids[0]
        model, tb, expected = PARTS[part]
        anchor = re.search(r'<a class="product-item-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
        prices = re.findall(r'data-price-amount="([0-9.]+)"\s+data-price-type="finalPrice"', card)
        if not anchor or sku != expected or len(prices) != 1:
            notes.append(f"{CENTRAL} {part}: missing or ambiguous product or price.")
            continue
        url = urljoin(stores.CENTRAL, html.unescape(anchor[1]))
        name = stores._text(anchor[2])
        if (not re.fullmatch(re.escape(stores.CENTRAL) + r"/[\w.-]+\.html", url)
                or not name.lower().startswith(model.lower()) or not _specs(name, tb) or EXCLUDE.search(text)):
            notes.append(f"{CENTRAL} {part}: product mismatch.")
            continue
        try:
            row = _row(CENTRAL, url, prices[0], part)
            if stores.UNAVAILABLE.search(text) or re.search(r"\bsold out\b", text, re.I):
                row["special_order"] = bool(re.search(r"\bspecial order\b", text, re.I))
                row["stock_known"] = "out of stock" in text.lower() and not stores._stores(card)
            elif stores._stores(card):
                _pickup(row, card, fetch(url), sku, name)
            rows.append(row)
        except Exception as exc:
            notes.append(f"{CENTRAL} {part}: {exc}")
    if not rows:
        notes.append(f"{CENTRAL}: no matching DGX Spark or GB10 listings.")
    return rows, notes


def _oem(page, seller, url, sku):
    product, offer = _product(page, url)
    name = stores._text(product["name"])
    if (product.get("sku") != sku or EXCLUDE.search(name)
            or not offer.get("itemCondition", "/NewCondition").endswith("/NewCondition")):
        raise ValueError("unexpected SKU or condition")
    status = offer.get("availability", "").rsplit("/", 1)[-1]
    if seller == ASUS:
        part = ASUS_SKUS[sku]
        text = stores._text(re.sub(r"<(script|style)\b[^>]*>.*?</\1>", "", page, flags=re.S | re.I))
        if (name != GX10 or f"Product Name: {part} Part Number: {sku}" not in text
                or not re.search(r"Memory 128 GB LPDDR5x", text) or "GB10" not in text):
            raise ValueError("unverified ASUS part or memory")
    else:
        part = sku
        prices = re.findall(r'<meta itemprop="price" content="([^"]+)"', page)
        if (product.get("mpn") != sku or product.get("url") != url or not _specs(name, PARTS[part][1])
                or not name.lower().startswith(PARTS[part][0].split()[0].lower() + " ")
                or not offer.get("itemCondition") or len(prices) != 1 or float(prices[0]) != float(offer["price"])):
            raise ValueError("unverified manufacturer part, price or configuration")
        labels = [stores._text(s).lower() for s in re.findall(r'class="ItemNav-InStock[^"]*">([^<]+)</p>', page)]
        if labels != [{"InStock": "in stock & ready to ship", "OutOfStock": "out of stock"}.get(status)]:
            status = ""
    # No location-specific delivery evidence on these pages.
    return dict(_row(seller, url, offer["price"], part), condition="new", in_stock=status == "InStock",
                stock_known=status in ("InStock", "OutOfStock"))


def _marketplace(page):
    page = re.sub(r"<(script|style|noscript|template)\b[^>]*>.*?</\1>", " ", page, flags=re.I | re.S)
    text = stores._text(page).split("Partners", 1)[0]
    text = re.sub(r"\(\$\d+(?:\.\d\d)? value\)", "", text)
    prices = re.findall(r"\$((?:\d{1,3}(?:,\d{3})+|\d+)\.\d{2})(?![\d,.])", text)
    if (not _specs(text) or "NVIDIA DGX Spark" not in text or "GB10" not in text
            or len(prices) != 1 or text.count("$") != 1 or not re.search(
                r"\b(?:add to cart|buy now|out of stock|quantity)\b", text, re.I) or re.search(
                r"\b(monthly|starting at|MSRP|discount|financing|CAD|AUD)\b|/mo\b", text, re.I)):
        raise ValueError("no unique direct DGX Spark USD price")
    return _row("NVIDIA", LINKS["NVIDIA"], prices[0].replace(",", ""), "940-54242-0000-000")


def _retail(page, seller):
    """Accept a single direct seller offer for an exact DGX SKU, never a related item."""
    matches = []
    part = "940-54242-0000-000" if seller == "Micro Center" else "NVDGXSPARK-PB"
    sellers = {"B&H", "B&H Photo Video"} if seller == "B&H" else {seller}
    for product in _products(page):
        name = stores._text(product.get("name", ""))
        if (str(product.get("sku")) not in (part, RETAIL_IDS[seller]) or product.get("mpn", part) != part
                or "dgx spark" not in name.lower() or EXCLUDE.search(name) or stores.UNAVAILABLE.search(name)
                or (not _specs(name) and (product.get("mpn") != part or re.search(r"\d\s*[GT]B", name, re.I)))):
            continue
        offer = product.get("offers")
        if (not isinstance(offer, dict) or offer.get("@type") != "Offer"
                or offer.get("priceCurrency") != "USD"
                or not offer.get("itemCondition", "").endswith("/NewCondition")
                or offer.get("seller", {}).get("name") not in sellers):
            continue
        url = LINKS[seller]
        if seller == "B&H":
            url = offer.get("url") or product.get("url", "")
            if not re.fullmatch(r"https://www\.bhphotovideo\.com/c/product/1938749-REG/[\w.-]+\.html", url):
                continue
        if any(u and u.split("?")[0] != url.split("?")[0] for u in (product.get("url"), offer.get("url"))):
            continue
        status = offer.get("availability", "").rsplit("/", 1)[-1]
        row = _row(seller, url, offer["price"], part)
        row.update(condition="new", stock_known=status in ("InStock", "OutOfStock", "SoldOut"),
                   in_stock=status == "InStock")
        location = offer.get("availableAtOrFrom", {}).get("name", "")
        destination = offer.get("shippingDetails", {}).get("shippingDestination", {})
        if row["in_stock"] and seller == "Micro Center":
            if re.fullmatch(r"(?:Micro Center - )?(?:CA - )?Santa Clara(?: Store)?", location, re.I):
                row["delivery"] = "Santa Clara pickup"
        elif (row["in_stock"] and POSTAL_CODE and not offer.get("shippingDetails", {}).get("doesNotShip")
              and destination.get("postalCode") == POSTAL_CODE
              and destination.get("addressCountry") == "US"):
            row["delivery"] = f"Shipping to {POSTAL_CODE}"
        matches.append(row)
    if len(matches) != 1:
        raise ValueError("no unique new DGX Spark offer from this seller")
    return matches[0]


def _store(fetch, seller):
    rows, notes = [], []
    if seller == ASUS:
        pages = {sku: f"https://eshop.asus.com/us/{sku.lower()}-asus-ascent-gx10.html" for sku in ASUS_SKUS}
    elif seller == TECH:
        pages = {sku: TECH_ROOT + slug + "/" + sku.lower() for sku, slug in TECH_PAGES.items()}
    else:
        pages = {"DGX Spark": LINKS[seller]}
    for sku, url in pages.items():
        try:
            if seller == CENTRAL:
                return _central(fetch)
            page = fetch(url)
            if seller in (ASUS, TECH):
                rows.append(_oem(page, seller, url, sku))
            elif seller == "NVIDIA":
                rows.append(_marketplace(page))
            else:
                rows.append(_retail(page, seller))
        except Exception as exc:
            notes.append(f"{seller} {sku}: {exc}")
            if isinstance(exc, OSError) and getattr(exc, "code", None) != 404:
                break
    return rows, notes


def scan(fetch):
    rows, notes = [], []
    # Keep a blocked retailer from delaying or suppressing checks at other stores.
    with ThreadPoolExecutor(max_workers=5) as pool:
        for offers, errors in pool.map(lambda seller: _store(fetch, seller), [*LINKS, ASUS, TECH]):
            rows.extend(offers)
            notes.extend(errors)
    return rows, notes
