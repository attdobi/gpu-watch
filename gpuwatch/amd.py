"""Observe new Radeon workstation cards at Tech-America by exact manufacturer SKU."""
import math
import re

from .nvidia import EXCLUDED, TECH, TECH_ROOT, _clean, _product

# The retail descriptions sometimes omit capacity. Require both the model name
# and the specific part number, including the 32 GB variant of the W7800.
CARDS = {
    "asrock-amd-radeon-ai-pro-r9700-graphic-card/r9700-ct-32g":
        ("ASRock", "AI PRO R9700", 32),
    "sapphire-amd-radeon-ai-pro-r9700-graphic-card/32358-01-20g":
        ("Sapphire", "AI PRO R9700", 32),
    "asus-amd-radeon-ai-pro-r9700-graphic-card/turbo-ai-pro-r9700-32g":
        ("ASUS", "AI PRO R9700", 32),
    "gigabyte-radeon-ai-pro-r9700-ai-top/gv-r9700ai-top-32gd":
        ("Gigabyte", "AI PRO R9700", 32),
    "amd-radeon-pro-w7800-professional-video-graphics-card-32gb/100-300000075":
        ("AMD", "PRO W7800", 32),
    "amd-radeon-pro-w7900-professional-video-graphics-card/100-300000074":
        ("AMD", "PRO W7900", 48),
    "hp-amd-radeon-pro-w7900-graphic-card/8f699aa":
        ("HP", "PRO W7900", 48),
}


def _row(page, suffix):
    url = TECH_ROOT + suffix
    brand, model, gb = CARDS[suffix]
    product, offer = _product(page, url)
    name = _clean(product["name"])
    sku = product["sku"]
    # ASRock uses spaces in the SKU where the URL uses dashes.
    if (product.get("url") != url or product.get("mpn") != sku
            or sku.lower().replace(" ", "-") != suffix.rsplit("/", 1)[1]
            or not re.search(rf"\bRadeon {model}\b", name, re.I)
            or EXCLUDED.search(name)
            or re.search(r"\b(?:open.box|workstation pc|system|repair|replacement)\b", name, re.I)
            or set(re.findall(r"\b(\d+)\s*GB\b", name, re.I)) - {str(gb)}
            or not offer.get("itemCondition", "").endswith("/NewCondition")):
        raise ValueError("card, condition or manufacturer SKU mismatch")
    price = float(offer["price"])
    markup = re.findall(r'<meta itemprop="price" content="([^"]+)"', page)
    if (not math.isfinite(price) or price <= 0 or len(markup) != 1
            or float(markup[0]) != price):
        raise ValueError("invalid or inconsistent item price")

    availability = offer.get("availability", "").rsplit("/", 1)[-1]
    labels = [_clean(s).lower() for s in re.findall(r'class="ItemNav-InStock[^"]*">([^<]+)</p>', page)]
    available = availability == "InStock" and labels == ["in stock & ready to ship"]
    unavailable = availability == "OutOfStock" and labels == ["out of stock"]
    prefix = "" if brand == "AMD" else brand + " "
    # Shipping nationwide does not establish fulfillment for a specific buyer.
    return dict(title=f"{prefix}AMD Radeon {model} {gb}GB GDDR6 ({sku})",
                seller=TECH, url=url, price=price, condition="new", delivery="",
                in_stock=available, stock_known=available or unavailable)


def scan(fetch):
    rows, issues = [], []
    for suffix in CARDS:
        try:
            rows.append(_row(fetch(TECH_ROOT + suffix), suffix))
        except Exception as error:
            issues.append(f"{TECH} {suffix.rsplit('/', 1)[1]}: {error}")
    return rows, issues
