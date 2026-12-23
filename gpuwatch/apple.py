"""US Mac Studio prices and retail inventory. Never treat a configurator as stock."""
import json
import math
import re

from .config import POSTAL_CODE

APPLE = "https://www.apple.com/shop/buy-mac/mac-studio"
EXPERCOM = "https://expercom.com/collections/mac-studio/products.json?limit=250"
_LD = re.compile(r"""<script\b[^>]*\btype=["']application/ld\+json["'][^>]*>(.*?)</script>""", re.I | re.S)


def _target(title):
    title = " ".join(title.lower().split())
    return (
        "mac studio" in title
        and re.search(r"\b8\s*tb\b", title)
        and ("m7 ultra" in title or
             ("m5 ultra" in title and re.search(r"\b(256|512)\s*gb\b", title)))
    )


def _product(page):
    for block in _LD.findall(page):
        try:
            obj = json.loads(block)
        except ValueError:
            continue
        if isinstance(obj, dict) and obj.get("@type") == "Product":
            return obj
    raise ValueError("no structured product data")


def _offer(product, seller, url):
    title = " ".join(product["name"].split())
    offers = product["offers"]
    if isinstance(offers, list):
        if len(offers) != 1:
            raise ValueError("ambiguous variant pricing")
        offers = offers[0]
    if not _target(title) or offers.get("@type") != "Offer" or offers.get("priceCurrency") != "USD":
        raise ValueError("no exact USD offer")
    price = float(offers["price"])
    if not (math.isfinite(price) and price > 0):
        raise ValueError("invalid item price")
    if offers.get("seller", {}).get("name", "Apple" if seller == "Apple" else "") != seller:
        raise ValueError("seller mismatch")
    stock = offers.get("availability", "").rsplit("/", 1)[-1]
    condition = offers.get("itemCondition", "").rsplit("/", 1)[-1]
    destination = offers.get("shippingDetails", {}).get("shippingDestination", {})
    ships_ca = destination.get("addressCountry") == "US" and "CA" in destination.get("addressRegion", [])
    delivery = "Shipping to California offered" if ships_ca else ""
    if (POSTAL_CODE and destination.get("addressCountry") == "US"
            and destination.get("postalCode") == POSTAL_CODE
            and not offers.get("shippingDetails", {}).get("doesNotShip")):
        delivery = f"Shipping to {POSTAL_CODE}"
    new = condition == "NewCondition" or (not condition and seller == "Apple")
    return dict(title=title, url=url, seller=seller, price=price, condition="new" if new else "",
                in_stock=stock == "InStock", stock_known=stock in {"InStock", "OutOfStock", "SoldOut"},
                delivery=delivery if stock == "InStock" else "")


def _apple(fetch, rows, issues):
    landing = fetch(APPLE)
    match = re.search(r"\bproductSelectionData\s*:\s*", landing)
    if not match:
        raise ValueError("Mac Studio configurator unavailable")
    data = json.JSONDecoder().raw_decode(landing, match.end())[0]
    memory = data["configDisplayValues"]["memory-dimensionMemory"]["variantOrder"]
    urls = set()
    for model in data["products"]:
        chip = re.fullmatch(r"m([57])ultra-(\d+)-(\d+)", model.get("priceKey", ""))
        if not chip or model.get("isComingSoon"):
            continue
        gen, cpu, gpu = chip.groups()
        for ram in memory:
            if not re.fullmatch(r"\d+(?:gb|tb)", ram) or (gen == "5" and ram not in ("256gb", "512gb")):
                continue
            urls.add(f"{APPLE}/m{gen}-ultra-chip-{cpu}-core-cpu-{gpu}-core-gpu-{ram}-memory-8tb-storage")
    if not urls:
        raise ValueError("no matching Ultra options found in the Mac Studio configurator")
    unknown = 0
    for url in sorted(urls):
        try:
            product = _product(fetch(url))
            # Invalid combinations fall back to the general Mac Studio price range.
            if product.get("url") == APPLE and product.get("name") == "Mac Studio":
                continue
            if product.get("url") != url:
                raise ValueError("different configuration returned")
            row = _offer(product, "Apple", url)
            if not row["stock_known"] or (row["in_stock"] and not row["delivery"]):
                unknown += 1
            rows.append(row)
        except Exception as error:
            issues.append(f"Apple {url.rsplit('/', 1)[-1]}: {error}")
    if unknown:
        issues.append(f"Apple: {unknown} configured prices without verified stock or shipping. No alerts for these.")
    if not any(r["seller"] == "Apple" for r in rows):
        issues.append("Apple: no verified exact configuration prices")


def _expercom(fetch, rows, issues):
    products = json.loads(fetch(EXPERCOM))["products"]
    if not products or not any("Mac Studio" in p["title"] for p in products):
        raise ValueError("missing Mac Studio catalog")
    if len(products) >= 250:
        issues.append("Expercom: catalog reached 250 items, coverage may be incomplete")
    for item in products:
        if not _target(item["title"]):
            continue
        try:
            handle = item["handle"]
            if not re.fullmatch(r"[a-z0-9-]+", handle):
                raise ValueError("invalid product handle")
            url = "https://expercom.com/products/" + handle
            product = _product(fetch(url))
            if product.get("url") != url or product["name"] != item["title"]:
                raise ValueError("catalog and product do not match")
            row = _offer(product, "Expercom", url)
            variant, = item["variants"]
            if variant.get("available") is not row["in_stock"] or float(variant["price"]) != row["price"]:
                raise ValueError("catalog and item page disagree on stock or price")
            if not row["stock_known"] or (row["in_stock"] and not (row["delivery"] and row["condition"])):
                issues.append(f"Expercom: incomplete stock, shipping or condition for {item['title']}")
            rows.append(row)
        except Exception as error:
            issues.append(f"Expercom {item['title']}: {error}")


def scan(fetch):
    rows, issues = [], []
    for name, source in (("Apple", _apple), ("Expercom", _expercom)):
        try:
            source(fetch, rows, issues)
        except Exception as error:
            issues.append(f"{name}: {error}")
    return rows, issues
