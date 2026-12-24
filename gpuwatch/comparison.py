"""Compare prices by retailer and exact configuration outside the alert path."""
from datetime import datetime, timedelta
from html import escape
from urllib.parse import quote_plus, urlsplit
from zoneinfo import ZoneInfo
import re

from studio import PAGES, SKUS
from . import bestbuy, direct, ebay, spark, studio_extra, workstation_extra
from .policy import classify
from .systems import GB10, MACS, SPARK, gpu_cores, storage
from .value import GPU_SPECS, RADEON_SPECS

HOSTS = {
    "ASUS eShop US": "eshop.asus.com",
    "Adorama": "www.adorama.com",
    "Abt": "www.abt.com",
    "CDW": "www.cdw.com",
    "Amazon US (seller unverified)": "www.amazon.com",
    "Apple": "www.apple.com",
    "B&H": "www.bhphotovideo.com",
    "Best Buy": "www.bestbuy.com",
    "Central Computers": "www.centralcomputer.com",
    "Expercom": "expercom.com",
    "Micro Center": "www.microcenter.com",
    "Newegg": "www.newegg.com",
    "PNY": "www.pny.com",
    "NVIDIA": "marketplace.nvidia.com",
    "Tech-America": "www.tech-america.com",
}


def product_link(row):
    """Allow known retailer paths and the narrowly validated eBay listing forward."""
    try:
        url = urlsplit(row["url"])
    except ValueError:
        return ""
    if row["seller"] == "eBay" and row.get("quote_source") == ebay.SOURCE:
        return row["url"] if ebay.valid_link(row["url"]) else ""
    if (url.scheme != "https" or url.netloc != HOSTS.get(row["seller"])
            or not url.path.startswith("/") or url.path.startswith("//")
            or re.search(r'[\\\x00-\x20]', url.path)):
        return ""
    # Use only the public store selector for Santa Clara. Never copy a visitor's query.
    query = "storeid=195" if row["seller"] == "Micro Center" else ""
    return url._replace(query=query, fragment="").geturl()


PACIFIC = ZoneInfo("America/Los_Angeles")
AMAZON = "Amazon US (seller unverified)"
NAMES = {**{name: name for name in HOSTS}, AMAZON: "Amazon", "B&H": "B&H Photo", "Apple": "Apple Store",
         "NVIDIA": "NVIDIA Marketplace", "Micro Center": "Micro Center · Santa Clara",
         "Central Computers": "Central Computers", "PNY": "PNY"}
# Exact B&H configuration pages reviewed separately from automated direct checks.
BH_PRICES = {"Z1U500071": 12999, "Z1U50009R": 14299, "Z1U5000TM": 25799}
BH_REFERENCES = [
    dict(title=f"Mac Studio M5 Ultra {SKUS[sku][1]}-core GPU {SKUS[sku][0]}GB 8TB {sku}",
         seller="B&H", url=PAGES[sku], price=price, observed="2026-12-22",
         special_order=sku == "Z1U500071", coming_soon=sku != "Z1U500071")
    for sku, price in BH_PRICES.items()
]
# Separate price observations from the Santa Clara category page (store 195)
# and B&H's US product pages. The date belongs to the observation, never to the job.
MC = "https://www.microcenter.com/product/"
BH = "https://www.bhphotovideo.com/c/product/"
CARD_REFERENCES = [
    dict(title=title, price=price, seller="Micro Center" if url.startswith(MC) else "B&H",
         url=url, observed="2026-12-22")
    for title, price, url in (
        ("Gigabyte RTX 5090 MASTER ICE 32GB", 6899.99,
         MC + "690489/gigabyte-nvidia-geforce-rtx-5090-master-ice-overclocked-triple-fan-32gb-gddr7-pcie-50-graphics-card"),
        ("NVIDIA RTX PRO 6000 Blackwell Max-Q 96GB OEM", 13499.99,
         MC + "711666/nvidia-rtx-pro-6000-blackwell-max-q-single-fan-ai-workstation-graphics-card-(oem)"),
        ("NVIDIA RTX PRO 6000 Blackwell Workstation Edition 96GB OEM", 16999.99,
         MC + "711665/nvidia-rtx-pro-6000-blackwell-workstation-edition-dual-fan-ai-workstation-graphics-card-(oem)"),
        ("PNY RTX PRO 5000 Blackwell 72GB", 8999.99,
         MC + "709071/pny-nvidia-rtx-pro-5000-blackwell-single-fan-72gb-gddr7-pcie-50-graphics-card"),
        ("Gigabyte Radeon AI PRO R9700 TOP 32GB", 1799.99,
         MC + "699521/gigabyte-amd-radeon-ai-pro-r9700-top-single-fan-ai-workstation-graphics-card"),
        ("ASUS Turbo Radeon AI PRO R9700 32GB", 2499.99,
         BH + "1928519-REG/asus_turbo_ai_pro_r9700_32g_turbo_radeon_ai_pro.html"),
        ("AMD Radeon PRO W7800 32GB", 2499,
         BH + "1765537-REG/amd_100_300000075_radeon_pro_w7800_graphic.html"),
        ("AMD Radeon PRO W7900 Dual Slot 48GB", 3995,
         BH + "1973610-REG/amd_100_300000170_radeon_pro_w7900_dual_slot.html"),
    )
]


def references(rows, previous, timestamp):
    """Keep last-seen prices for seven calendar days without rolling dates forward."""
    now = datetime.fromisoformat(timestamp).astimezone(PACIFIC)
    current = {r["url"] for r in rows if not r.get("quote_source")}
    candidates = [*BH_REFERENCES, *CARD_REFERENCES, *direct.REFERENCE_ROWS, *bestbuy.REFERENCE_ROWS]
    if previous.get("checked"):
        for r in previous.get("listings", []):
            if r.get("seller") in NAMES and not r.get("quote_source"):
                candidates.append(dict(r, observed=previous["checked"],
                                       sold_out=r.get("stock_known") is True and r.get("in_stock") is False))
    candidates.extend(previous.get("references", []))
    candidates.extend(r for r in rows if r.get("quote_source"))
    by_url = {}
    for r in candidates:
        if r["seller"] == "eBay" or r["url"] in current or not product_link(r):
            continue
        stamp = datetime.fromisoformat(r["observed"])
        source = r.get("quote_source", "Last seen")
        if source in ("GPU Restock", "AppleInsider"):
            if not stamp.tzinfo or not timedelta() <= now - stamp <= timedelta(hours=24):
                continue
        elif source == "StockMaid":
            if not 0 <= (now.astimezone(ZoneInfo("UTC")).date() - stamp.date()).days <= 1:
                continue
        elif not 0 <= (now.date() - stamp.date()).days < 7:
            continue
        if r["url"] in by_url and by_url[r["url"]]["observed"] > r["observed"]:
            continue
        # Store only price facts. A historical stock status never counts as proof.
        by_url[r["url"]] = dict(title=r["title"], seller=r["seller"], url=r["url"], price=r["price"],
                                observed=r["observed"], quote_source=source, sold_out=bool(r.get("sold_out")),
                                special_order=bool(r.get("special_order")), coming_soon=bool(r.get("coming_soon")),
                                condition="", delivery="", in_stock=False, stock_known=False)
    return classify(by_url.values())


def _variant(row):
    model = row["model"]
    if model == "RTX PRO 6000":
        return "Max-Q" if re.search(r"max[- ]?q", row["title"], re.I) else "Workstation"
    if model in GB10:
        return storage(row["title"]).lower()
    if model.startswith("Mac Studio"):
        cores, ssd = gpu_cores(row["title"]), storage(row["title"])
        # Keep the published 8 TB links stable.
        return cores if ssd == "8TB" else f"{cores}-{ssd.lower()}"
    return ""


def configuration(row):
    return row["model"], row["gb"], _variant(row)


def models():
    for model, gb, _ in GPU_SPECS + RADEON_SPECS:
        for version in (("Workstation", "Max-Q") if model == "RTX PRO 6000" else ("",)):
            yield (model, gb, version), f"{model} {version}".strip() + f" · {gb} GB"
    for gb, cores, _ in SKUS.values():
        yield ("Mac Studio M5 Ultra", gb, str(cores)), f"M5 Ultra · {gb}GB · {cores}-core GPU · 8TB"
    for model, drives in GB10.items():
        for ssd in drives:
            yield (model, 128, ssd.lower()), f"{model} · 128 GB · {ssd} SSD"
    for model, (gb, counts, drives) in MACS.items():
        for cores in counts:
            for ssd in drives:
                if model == "Mac Studio M5 Ultra" and ssd == "8TB":
                    continue
                version = str(cores) if ssd == "8TB" else f"{cores}-{ssd.lower()}"
                yield (model, gb, version), f"{model} · {gb} GB · {cores}-core GPU · {ssd} SSD"


def mac_parts(version):
    cores, _, drive = version.partition("-")
    return cores, drive.upper() or "8TB"


def _stores(key):
    model, gb, version = key
    mac = model.startswith("Mac")
    if mac:
        cores, ssd = mac_parts(version)
        chip = f"{cores}-core GPU" if cores else ""
        query = f"{model} {chip} {gb}GB {ssd}"
    elif model in GB10:
        query = f"{model} {gb}GB {version.upper()}"
    else:
        query = f"{model} {version} {gb}GB"
    if model.startswith("RTX PRO"):
        query += " Blackwell"
    term = quote_plus(" ".join(query.split()))
    links = {
        "Best Buy": "https://www.bestbuy.com/site/searchpage.jsp?st=" + term,
        AMAZON: "https://www.amazon.com/s?k=" + term,
        "B&H": "https://www.bhphotovideo.com/c/search?sts=ma&q=" + term,
        "eBay": "https://www.ebay.com/sch/i.html?_nkw=" + term + "&LH_BIN=1&LH_ItemCondition=1000&LH_PrefLoc=1",
    }
    if mac:
        if model != "Mac Studio M5 Ultra" or ssd != "8TB":
            return {"Apple": "https://www.apple.com/shop/buy-mac/mac-studio", **links, **studio_extra.links(model, ssd)}
        sku = next(k for k, (size, cores, _) in SKUS.items() if (size, str(cores)) == (gb, version))
        links["B&H"] = PAGES[sku]
        return {"Apple": "https://www.apple.com/shop/buy-mac/mac-studio", **links,
                "Expercom": "https://expercom.com/pages/price-list"}
    if key in workstation_extra.BH:
        links["B&H"] = workstation_extra.BH[key]
    if (model, gb) in direct.DIRECT_LINKS:
        manufacturers = direct.DIRECT_LINKS[model, gb]
        links["NVIDIA"] = manufacturers.get("NVIDIA", "https://marketplace.nvidia.com/en-us/")
        links["PNY"] = manufacturers["PNY"]
        if version == "Max-Q":
            links["NVIDIA"] = next(r["url"] for r in direct.REFERENCE_ROWS if "Max-Q" in r["title"])
            links["PNY"] = "https://www.pny.com/nvidia-rtx-pro-6000-blackwell-max-q"
    links.update({"Central Computers": "https://www.centralcomputer.com/catalogsearch/result/?q=" + term,
                  "Micro Center": "https://www.microcenter.com/search/search_results.aspx?storeid=195&Ntt=" + term,
                  "Newegg": "https://www.newegg.com/p/pl?d=" + term})
    if model == SPARK and version == "4tb":
        links.update(spark.LINKS)
    return links


# Only fixed labels may reach the public report. Never copy raw delivery details.
REASONS = {"Above limit", "Delivery unverified", "Seller or condition unverified", "Apple price unverified",
           "Santa Clara pickup unverified", "Unavailable", "Stock unverified", "Comparison only"}
UNAVAILABLE = {"Unavailable", "Coming soon", "Special order"}


def status(row):
    if row.get("sold_out") or (row.get("stock_known") is True and row.get("in_stock") is False):
        return "Unavailable"
    if row.get("coming_soon"):
        return "Coming soon"
    if row.get("special_order"):
        return "Special order"
    if row.get("quote_source") or row.get("stock_known") is not True or row.get("in_stock") is not True:
        return "Stock unverified"
    if row["model"].startswith("Radeon"):
        return "Comparison only"
    if row.get("reason") in REASONS:
        return row["reason"]
    if row.get("reason") != "" or row.get("condition") != "new" or not row.get("delivery"):
        return "Unverified"
    return "Verified"


def offer_order(row):
    """Use the same choice for the model summary and its retailer tile."""
    state = status(row)
    return (bool(row.get("quote_source")), state != "Verified", state in UNAVAILABLE,
            row["price"], "Founders Edition" not in row["title"], row["seller"], product_link(row))


def _stock(row):
    state = status(row)
    if state in UNAVAILABLE:
        return "Sold out" if state == "Unavailable" else state
    if state == "Verified":
        return "Verified pickup" if "pickup" in row["delivery"].lower() else "Verified"
    if row["seller"] == "Apple":
        return "Configured price"
    if row["seller"] == "Best Buy" and "Marketplace" in row["title"]:
        return "Marketplace"
    if row.get("in_stock") and row.get("stock_known"):
        return "Check fulfillment"
    return "Stock unverified"


def _tile(shop, link, rows, best):
    name = NAMES.get(shop, shop)
    candidates = [r for r in rows if r["seller"] == shop]
    if shop == "eBay" and candidates:
        # The provider's outbound URL is for user clicks only. Never fetch it.
        row = candidates[0]
        return (f'<a class="store" href="{escape(product_link(row))}" target="_blank" '
                f'rel="sponsored noopener noreferrer" title="{escape(row["title"])}">'
                f'<b>eBay ↗</b><strong>${row["price"]:,.2f}</strong>'
                '<span>Check shipping</span><small>BuyAIGear · affiliate link</small></a>')
    if shop == "PNY" and not candidates:
        brand = [r for r in rows if re.search(r"\bPNY\b", r["title"], re.I)]
        brand = [r for r in brand if r["seller"] != "eBay"]
        alternate = [r for r in brand if r["seller"] != "NVIDIA"]
        if alternate and not any(r["seller"] == "NVIDIA" and r not in brand for r in rows):
            candidates = alternate
        else:
            candidates = [r for r in brand if r["seller"] == "NVIDIA"] or brand
    if shop == "NVIDIA" and best not in candidates:
        candidates = [r for r in candidates if not re.search(r"\bPNY\b", r["title"], re.I)] or candidates
    if not candidates:
        return (f'<a class="store missing" href="{escape(link)}" target="_blank" rel="noopener noreferrer">'
                f'<b>{escape(name)} ↗</b><strong>Check store</strong><span>No recent price</span></a>')

    row = min(candidates, key=offer_order)
    featured = row is best and row["seller"] == shop and status(row) == "Verified"
    style = "store featured" if featured else "store"
    source = _stock(row)
    note = ""
    if row.get("quote_source") and row.get("observed"):
        stamp = datetime.fromisoformat(row["observed"])
        if stamp.tzinfo:
            stamp = stamp.astimezone(PACIFIC)
        day = stamp.strftime("%b %d").replace(" 0", " ")
        if row["quote_source"] == "StockMaid":
            day += " UTC"
        note = escape(row["quote_source"]) + " · " + day
    if shop == "PNY" and row["seller"] != "PNY":
        name = "PNY via " + {"NVIDIA": "NVIDIA", AMAZON: "Amazon"}.get(row["seller"], row["seller"])
    if shop == "NVIDIA" and "PNY" in row["title"]:
        name = "NVIDIA · PNY card"
    if shop == "Best Buy" and "Founders Edition" in row["title"]:
        name = "Best Buy · FE"
    price = f'${row["price"]:,.2f}'
    return (f'<a class="{style}" href="{escape(product_link(row))}" title="{escape(row["title"])}" '
            f'target="_blank" rel="noopener noreferrer"><b>{escape(name)} ↗</b>'
            f'<strong>{price}</strong><span>{source}</span><small>{note}</small></a>')


def panel_id(key):
    model, gb, edition = key
    return f'{model}-{gb}-{edition}'.lower().replace(' ', '-').rstrip('-')


def store_grid(key, matches, best=None, marketplace=()):
    """Show retailers with verified offers first, then price checks and manual lookups."""
    shops = _stores(key)
    priced = {}
    for row in sorted(matches, key=offer_order):
        priced.setdefault(row["seller"], product_link(row))
    shops = {**priced, **shops}
    tiles = "".join(_tile(name, link, marketplace if name == "eBay" else matches, best)
                    for name, link in shops.items())
    return f'<div class="stores">{tiles}</div>'


def store_prices(rows, quotes, marketplace=()):
    groups = {}
    for row in [*rows, *quotes]:
        if row["seller"] != "eBay" and product_link(row):
            groups.setdefault(configuration(row), []).append(row)
    panels = []
    for key, label in models():
        grid = store_grid(key, groups.get(key, []), marketplace=[r for r in marketplace if configuration(r) == key])
        panels.append(f'<details><summary>{label}</summary>{grid}</details>')
    return f'<section id="compare"><h2>Store prices</h2>{"".join(panels)}{SOURCE_NOTE}</section>'


SOURCE_NOTE = """<p class="source-note">Prices in USD before tax. Each link opens the product or store.
    Dated prices, <a href="https://prices.appleinsider.com/" target="_blank" rel="noopener noreferrer">AppleInsider</a>,
    <a href="https://www.gpurestock.com/coverage" target="_blank" rel="noopener noreferrer">GPU Restock</a>
    and <a href="https://stockmaid.com/skus/6614151" target="_blank" rel="noopener noreferrer">StockMaid</a>
    reports are for comparison only. eBay item prices exclude shipping. <a href="https://buyaigear.com/agents"
    target="_blank" rel="noopener noreferrer">BuyAIGear</a> may earn a commission on eBay listing links.
    Confirm the exact item, stock and pickup location before buying.</p>"""


STORE_STYLE = """
#compare{margin:0 0 28px}
.stores{display:flex;flex-wrap:wrap;border:1px solid #d9e4e2;border-radius:14px;background:#dfebe7;overflow:hidden;gap:1px}
.store{flex:1 1 200px;min-width:0;display:block;padding:14px 18px;background:white;text-decoration:none;color:#102d31;overflow-wrap:anywhere}
.store.featured{background:#f1f6fa;box-shadow:inset 0 3px #758ba0}
.entry.good .store.featured{background:#ecfbf5;box-shadow:inset 0 3px #168363}
.store:hover{background:#f3faf7;text-decoration:none}
.store:hover b{text-decoration:underline}
.store b,.store span,.store small{font-size:12px;color:#526a6d;font-weight:500;display:block;line-height:1.45;margin:0;padding:0;background:none}
.store b{font-weight:650;color:#196653}
.store strong{display:block;margin:4px 0;font-size:19px;letter-spacing:-.03em}
.store.missing strong{font-size:15px;line-height:1.9;color:#566c70;font-weight:500}
.source-note{font-size:13px;line-height:1.5;color:#566c70;margin:12px 2px 0}
.source-note a{color:#086648;text-decoration:underline}
#compare details{padding:12px;background:#fff;border-color:#d9e4e2;color:#173b3c}
#compare details[open] summary{margin-bottom:12px}
@media(max-width:740px){
.store{flex-basis:45%;padding:11px 12px}.store strong{font-size:17px}.store b,.store small,.store span{font-size:11px}
}
"""
