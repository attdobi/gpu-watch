"""US NVIDIA card offers from product pages, never from manufacturer MSRP."""
import html
import json
import math
import re

ASUS = "ASUS eShop US"
TECH = "Tech-America"
CATALOG = "https://eshop.asus.com/us/catalogsearch/result/?q=5090&product_list_limit=36"
TECH_ROOT = "https://www.tech-america.com/item/"
# Match the exact manufacturer SKU and memory on the retailer's product page.
PRO = {
    "pny-nvidia-rtx-8482-blackwell-pro-5000-graphic-card/vcnrtxpro5000b-pb": (5000, 48),
    "pny-nvidia-rtx-pro-5000-graphic-card/vcnrtxpro5000b72-pb": (5000, 72),
    "pny-rtx-pro-6000-blackwell-max-q-workstation-edition-graphics-card/vcnrtxpro6000bq-taa": (6000, 96),
}
EXCLUDED = re.compile(r"\b(?:server|laptop|bundle|desktop|refurbished|used|open.box|pre.order|pre.owned|renewed|kit)\b", re.I)


def _clean(text):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", text)).replace("™", "").split())


def _asus_urls(catalog):
    links = re.findall(r'<a class="product-item-link" href="(https://eshop\.asus\.com/us/[^"]+)">(.*?)</a>', catalog, re.S)
    return list(dict.fromkeys(url for url, title in links
                              if re.search(r"\bRTX\s*5090\s+32\s*GB\s+GDDR7\b", _clean(title), re.I)
                              and not EXCLUDED.search(_clean(title))))


def _product(page, url):
    for raw in re.findall(r'<script[^>]+type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        if not isinstance(data, dict) or data.get("@type") != "Product":
            continue
        offer = data.get("offers")
        if (isinstance(offer, dict) and offer.get("@type") == "Offer"
                and offer.get("url") == url and offer.get("priceCurrency") == "USD"):
            return data, offer
    raise ValueError("missing matching USD product offer")


def _row(page, url, seller):
    product, offer = _product(page, url)
    title = _clean(product["name"])
    price = float(offer["price"])
    if not math.isfinite(price) or price <= 0 or EXCLUDED.search(title):
        raise ValueError("unexpected price, product or condition")
    status = offer["availability"].rsplit("/", 1)[-1]
    if status not in ("InStock", "OutOfStock", "BackOrder", "PreOrder", "Discontinued"):
        raise ValueError("unrecognized availability")
    stock = status == "InStock"
    condition = offer.get("itemCondition", "").rsplit("/", 1)[-1]
    delivery = ""
    if seller == ASUS:
        if not re.search(r"\bRTX\s*5090\s+32\s*GB\s+GDDR7\b", title, re.I):
            raise ValueError("unrecognized ASUS graphics card")
        if (stock and "Ground shipping is only offered to the 48 continental states" in page
                and not re.search(r"pickup only|cannot ship|out of stock|backorder", page, re.I)):
            delivery = "Continental US ground shipping offered. Confirm ZIP at checkout."
        condition = condition or "NewCondition"  # ASUS direct retail, excluding reconditioned titles
    else:
        model, memory = PRO[url.removeprefix(TECH_ROOT)]
        sku = url.rsplit("/", 1)[-1].upper()
        if (product.get("sku") != sku or not re.search(rf"\bPRO\s*{model}\b", title, re.I)
                or not re.search(rf"\b{memory}\s*GB\s+GDDR7\b", title, re.I)
                or (model == 6000 and "max-q workstation edition" not in title.lower())):
            raise ValueError("product inconsistent with manufacturer SKU")
        edition = " Max-Q Workstation Edition" if model == 6000 else ""
        title = f"PNY NVIDIA RTX PRO {model} Blackwell{edition} {memory}GB GDDR7 ({sku})"
        destination = offer.get("shippingDetails", {}).get("shippingDestination", {})
        if stock:
            label = re.search(r'class="ItemNav-InStock[^"]*">([^<]+)</p>', page)
            if not label or _clean(label[1]).lower() != "in stock & ready to ship":
                raise ValueError("missing retailer stock confirmation")
            if destination.get("addressCountry") == "US" and not destination.get("addressRegion"):
                delivery = "Ready to ship within the US. Confirm ZIP at checkout."
    return dict(title=title, seller=seller, price=price, url=url, in_stock=stock,
                condition="new" if condition == "NewCondition" else "", delivery=delivery)


def scan(fetch):
    rows, issues = [], []
    urls = [(TECH, TECH_ROOT + suffix) for suffix in PRO]
    try:
        cards = _asus_urls(fetch(CATALOG))
        if not cards:
            raise ValueError("no standalone 5090 links found in catalog")
        urls.extend((ASUS, url) for url in cards)
    except Exception as exc:
        issues.append(f"{ASUS} catalog: {exc}")
    for seller, url in urls:
        try:
            rows.append(_row(fetch(url), url, seller))
        except Exception as exc:
            issues.append(f"{seller} {url.rsplit('/', 1)[-1]}: {exc}")
    return rows, issues
