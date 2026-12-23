"""Read direct Best Buy product offers independently of the search results."""
import json
import math
import re

from .stores import _products

_BASE = "https://www.bestbuy.com/product/"
URLS = {
    "RTX 5090": _BASE + "nvidia-geforce-rtx-5090-founders-edition-32gb-gddr7-pci-express-5-0-graphics-card-dark-gun-metal/J3GWYHGPCP",
    "PNY 5090": _BASE + "pny-geforce-rtx-5090-32gb-oc-gddr7-pci-express-5-0-graphics-card-with-triple-fan-black/JXF2C46ZK2",
    "R9700": _BASE + "xfx-radeon-ai-pro-radeon-ai-pro-r9700-rx-97xproaiy-32gb-256-bit-gddr6-pci-express-5-0-x16-graphics-card/J39HPQ83H2",
    "RTX PRO 5000": _BASE + "pny-nvidia-rtx-pro-5000-blackwell-architecture-48gb-gddr7-pci-express-5-0-graphics-card-black/JXF2C46FF5",
    "RTX PRO 6000": _BASE + "pny-nvidia-rtx-pro-6000-blackwell-architecture-96gb-gddr7-pci-express-5-0-workstation-edition-graphics-card-black/JXF2C4RCJ5",
    "W7800": _BASE + "gigabyte-radeon-ai-pro-w7800-32gb-gddr6-pci-express-4-0-x16-atx-graphics-card-radeon-pro-w7800-ai-top-32g/J3ZW92V49F",
    "W7900": _BASE + "amd-radeon-pro-w7900-graphic-card-48-gb-gddr6-full-height-384-bit-bus-width-pci-express-4-0-x16-displayport/JXKX9WS2ZX",
}
# A single Best Buy product can have several seller-specific SKU numbers.
_PRODUCTS = {
    "PNY 5090": ("6617116", "PNY NVIDIA GeForce RTX 5090 Overclocked 32GB"),
    "RTX 5090": ("6614151", "NVIDIA GeForce RTX 5090 Founders Edition 32GB"),
    "R9700": ("12597118", "XFX AMD Radeon AI PRO R9700 32GB"),
    "RTX PRO 5000": ("12859858", "PNY NVIDIA RTX PRO 5000 Blackwell 48GB"),
    "RTX PRO 6000": ("12680356", "PNY NVIDIA RTX PRO 6000 Blackwell Workstation Edition 96GB"),
    "W7800": ("13103323", "Gigabyte AMD Radeon PRO W7800 32GB"),
    "W7900": ("12157724", "AMD Radeon PRO W7900 48GB"),
}
# Dated observations from the linked product pages. Keep separate from scan() and alerts.
REFERENCE_ROWS = [
    dict(title=_PRODUCTS["RTX 5090"][1], seller="Best Buy", price=1999.99,
         url=URLS["RTX 5090"], observed="2026-12-22", sold_out=True),
    dict(title=_PRODUCTS["PNY 5090"][1], seller="Best Buy", price=1999.99,
         url=URLS["PNY 5090"], observed="2026-12-22", sold_out=True),
    dict(title=_PRODUCTS["R9700"][1] + " (Marketplace · Newegg Official)", seller="Best Buy", price=2225.99,
         url=URLS["R9700"], observed="2026-12-22"),
    dict(title=_PRODUCTS["RTX PRO 5000"][1] + " (Marketplace · Newegg Official)", seller="Best Buy", price=8161.99,
         url=URLS["RTX PRO 5000"], observed="2026-12-22"),
]


def _row(page, key, *, require_bestbuy=False):
    sku, title = _PRODUCTS[key]
    capacity = re.search(r"(\d+)GB", title)[1]
    matches = []
    for block in re.findall(r"""<script\b[^>]*type=["']application/ld\+json["'][^>]*>(.*?)</script>""",
                            page, re.I | re.S):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        for product in _products(data):
            if str(product.get("sku")) != sku:
                continue
            name = " ".join(product.get("name", "").upper().split())
            model = "RTX 5090" if key == "PNY 5090" else key
            if (not re.search(rf"\b{model}\b", name)
                    or (key == "PNY 5090" and "PNY" not in name)
                    or set(re.findall(r"\b(\d+)\s*GB\b", name)) != {capacity}
                    or (key.startswith("RTX PRO") and "BLACKWELL" not in name)
                    or (key == "RTX PRO 6000" and "WORKSTATION" not in name)
                    or (key == "RTX 5090" and "FOUNDERS EDITION" not in name)
                    or re.search(r"OPEN.BOX|REFURB|PRE.OWNED|USED|BUNDLE|SERVER|LAPTOP|WATER.BLOCK|GAMING PC", name)):
                continue
            offers = product.get("offers")
            if require_bestbuy:
                # Comparison sites can list several retailers under the same Best Buy SKU.
                choices = offers if isinstance(offers, list) else [offers]
                offers = [o for o in choices if isinstance(o, dict) and isinstance(o.get("seller"), dict)
                          and o["seller"].get("name") == "Best Buy"]
            if isinstance(offers, list) and len(offers) == 1:
                offers = offers[0]
            if not isinstance(offers, dict) or offers.get("@type") != "Offer" or offers.get("priceCurrency") != "USD":
                continue
            if offers.get("itemCondition", "NewCondition").rsplit("/", 1)[-1] != "NewCondition":
                continue
            if type(offers.get("price")) not in (str, int, float):
                continue
            price = float(offers["price"])
            if not math.isfinite(price) or price <= 0:
                continue
            availability = offers.get("availability", "").rsplit("/", 1)[-1]
            seller = offers.get("seller") or {}
            name = seller.get("name") if isinstance(seller, dict) else seller
            suffix = " (Marketplace)" if name and name != "Best Buy" else ""
            # Even an InStock offer has no reliable local delivery evidence here.
            matches.append(dict(title=title + suffix, seller="Best Buy", price=price, url=URLS[key],
                                in_stock=False, stock_known=availability in ("OutOfStock", "SoldOut"),
                                condition="", delivery=""))
    if len(matches) != 1:
        raise ValueError("no single matching USD offer")
    return matches[0]


def scan(fetch):
    rows, issues = [], []
    for key, url in URLS.items():
        try:
            page = fetch(url)
        except Exception as error:
            issues.append(f"Best Buy {key}: {error}. Remaining direct checks skipped.")
            break
        if re.search(r"<title[^>]*>[^<]*(?:access denied|captcha|robot check|verify you are human)", page, re.I):
            issues.append("Best Buy: verification required. Remaining direct checks skipped.")
            break
        try:
            rows.append(_row(page, key))
        except (ValueError, TypeError, AttributeError) as error:
            issues.append(f"Best Buy {key}: {error}.")
    return rows, issues
