"""New Mac Studios with 128 GB or 512 GB unified memory, by exact configuration."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import datetime
import json
import math
import re
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

from .apple import APPLE, EXPERCOM, _LD
from .config import POSTAL_CODE
from .stores import _products

# Chip -> CPU cores, GPU cores, unified memory. A 512GB SSD is not 512GB of RAM.
CHIPS = {"M5 Max": (18, 40, 128), "M5 Ultra": (36, 80, 512),
         "M4 Max": (16, 40, 128), "M3 Ultra": (32, 80, 512)}
GUIDES = ("https://prices.appleinsider.com/mac-studio-m5-max",
          "https://prices.appleinsider.com/mac-studio-2025")
SELLERS = {"Apple": ("Apple",), "Expercom": ("Expercom",),
           "Abt": ("Abt Electronics",),
           "Adorama": ("Adorama", "Adorama Camera"), "Micro Center": ("Micro Center",),
           "B&H": ("B&H", "B&H Photo", "B&H Photo Video")}
ABT = {
    "Z1U4000EF": "https://www.abt.com/Apple-Mac-Studio-Desktop-M5-Max-128GB-Unified-Memory-"
                 "1TB-SSD-in-Silver-Z1U4000EF/p/248640.html",
    "Z1U4000F2": "https://www.abt.com/Apple-Mac-Studio-Desktop-Apple-M5-Max-128GB-Unified-Memory-"
                 "2TB-SSD-in-Silver-Z1U4000F2/p/248641.html",
}


@dataclass(frozen=True)
class Part:
    chip: str
    ssd: str
    sku: str
    bh: str
    mc: str = ""

    @property
    def title(self):
        _, gpu, ram = CHIPS[self.chip]
        return f"Mac Studio {self.chip} {gpu}-core GPU {ram}GB {self.ssd} SSD"

    @property
    def guide_name(self):
        cpu, gpu, ram = CHIPS[self.chip]
        return f"{self.chip}, {cpu}C CPU, {gpu}C GPU, {ram}GB, {self.ssd}"

    @property
    def expercom_name(self):
        cpu, gpu, ram = CHIPS[self.chip]
        return f"Mac Studio - {self.chip} {cpu}-core CPU {gpu}-core GPU - {ram}GB Memory - {self.ssd} Storage"

    def urls(self):
        urls = {"B&H": f"https://www.bhphotovideo.com/c/product/{self.bh}.html"}
        if self.chip.startswith("M5"):
            cpu, gpu, ram = CHIPS[self.chip]
            chip = self.chip.lower().replace(" ", "-")
            urls["Apple"] = (f"{APPLE}/{chip}-chip-{cpu}-core-cpu-{gpu}-core-gpu-"
                             f"{ram}gb-memory-{self.ssd.lower()}-storage")
            urls["Adorama"] = ("https://www.adorama.com/apple-mac-studio-desktop-computer-late-2026/p/ac"
                               + self.sku.lower())
        if self.mc:
            urls["Micro Center"] = (f"https://www.microcenter.com/product/{self.mc}/apple-mac-studio-"
                                    f"{self.sku.lower()}-%28mid-2026%29-desktop-computer?storeid=195")
        if self.sku in ABT:
            urls["Abt"] = ABT[self.sku]
        return urls


# US manufacturer part numbers and corresponding B&H product paths. Never follow
# a price guide's affiliate redirect or infer the selected option from its range.
PARTS = (
    Part("M5 Max", "512GB", "Z1U400052", "1997807-REG/apple_ms_m5m_15_mac_studio_m5_max"),
    Part("M5 Max", "1TB", "Z1U4000EF", "1997808-REG/apple_ms_m5m_16_mac_studio_m5_max", "719830"),
    Part("M5 Max", "2TB", "Z1U4000F2", "1997809-REG/apple_ms_m5m_17_mac_studio_m5_max", "715553"),
    Part("M5 Max", "4TB", "Z1U4000EP", "1997810-REG/apple_ms_m5m_18_mac_studio_m5_max"),
    Part("M5 Max", "8TB", "Z1U4000BA", "1997811-REG/apple_ms_m5m_19_mac_studio_m5_max"),
    Part("M5 Ultra", "1TB", "Z1U500039", "2011221-REG/apple_z1u5_01_mac_studio_m5_ultra"),
    Part("M5 Ultra", "2TB", "Z1U5000TD", "2011222-REG/apple_z1u5_02_mac_studio_m5_ultra"),
    Part("M5 Ultra", "4TB", "Z1U5000TJ", "2011223-REG/apple_z1u5_03_mac_studio_m5_ultra"),
    Part("M5 Ultra", "8TB", "Z1U5000TM", "2011224-REG/apple_z1u5_04_mac_studio_m5_ultra"),
    Part("M5 Ultra", "16TB", "Z1U5000TW", "2011225-REG/apple_z1u5_05_mac_studio_m5_ultra"),
    Part("M4 Max", "512GB", "Z1CD0013Y", "1884007-REG/apple_msm4max16_mac_studio_with_m4"),
    Part("M4 Max", "1TB", "Z1CD0LL/A", "1884008-REG/apple_msm4max17_mac_studio_with_m4"),
    Part("M4 Max", "2TB", "Z1CD00182", "1884009-REG/apple_msm4max18_mac_studio_with_m4"),
    Part("M4 Max", "4TB", "Z1CD00184", "1884010-REG/apple_msm4max19_mac_studio_with_m4"),
    Part("M4 Max", "8TB", "Z1CD00186", "1884011-REG/apple_msm4max20_mac_studio_with_m4"),
    Part("M3 Ultra", "1TB", "Z1CE000R8", "1884031-REG/apple_msm4ul21_mac_studio_with_m3"),
    Part("M3 Ultra", "2TB", "Z1CD001Q1", "1884032-REG/apple_msm4ul22_mac_studio_with_m3"),
    Part("M3 Ultra", "4TB", "Z1CD001Q3", "1884033-REG/apple_msm4ul23_mac_studio_with_m3"),
    Part("M3 Ultra", "8TB", "Z1CD001Q5", "1884034-REG/apple_msm4ul24_mac_studio_with_m3"),
    Part("M3 Ultra", "16TB", "Z1CD001Q7", "1884035-REG/apple_msm4ul25_mac_studio_with_m3"),
)


def links(model, storage):
    return next((p.urls() for p in PARTS if model == "Mac Studio " + p.chip and storage == p.ssd), {})


def _items(page):
    for block in _LD.findall(page):
        try:
            yield from _products(json.loads(block))
        except ValueError:
            continue


def _price(offer):
    if (offer.get("@type") != "Offer" or offer.get("priceCurrency") != "USD"
            or not re.fullmatch(r"[1-9]\d*(?:\.\d{1,2})?", str(offer.get("price")))):
        raise ValueError("missing single USD price")
    price = float(offer["price"])
    if not math.isfinite(price):
        raise ValueError("invalid price")
    return price


def _delivery(offer, seller):
    if seller == "Micro Center":
        place = offer.get("availableAtOrFrom", {}).get("name", "")
        if re.fullmatch(r"(?:Micro Center\s*[-–:]?\s*)?(?:CA - )?Santa Clara(?: Store)?", place, re.I):
            return "Santa Clara pickup"
        return ""
    shipping = offer.get("shippingDetails", {})
    destination = shipping.get("shippingDestination", {})
    if (not shipping.get("doesNotShip") and destination.get("addressCountry") == "US"
            and POSTAL_CODE and destination.get("postalCode") == POSTAL_CODE):
        return f"Shipping to {POSTAL_CODE}"
    return ""


def _matches(name, part, seller):
    cpu, gpu, ram = CHIPS[part.chip]
    if seller == "Apple":
        return name == (f"Mac Studio, {part.chip} Chip, {cpu}-core CPU, {gpu}-core GPU, "
                        f"{ram}GB memory, {part.ssd} storage")
    if seller == "Expercom":
        return name == part.expercom_name
    # Require the known MPN below as well. Reject mixed specs, accessories and bundles.
    name = name.lower()
    if (not re.search(r"^(?:apple )?mac studio\b", name) or re.search(
            r"\b(?:kit|bundle|applecare|used|refurbished|renewed|open.box|pre.owned|stand|case|"
            r"mount|dock|cable|rack|pre.?order|special order|back.?order|replacement)\b", name)):
        return False
    drives = {n + unit for n, unit in re.findall(
        r"\b(\d+)\s*(tb|gb)\s+(?:ssd|storage|solid state)\b", name)}
    return (set(re.findall(r"\bm\d+ (?:max|ultra|pro)\b", name)) == {part.chip.lower()}
            and drives <= {part.ssd.lower()}
            and set(re.findall(r"\b(\d+)[ -]core gpu\b", name)) <= {str(gpu)}
            and set(re.findall(r"\b(\d+)[ -]core cpu\b", name)) <= {str(cpu)}
            and set(re.findall(r"\b(\d+)\s*gb\s+(?:unified|memory|ram)\b", name)) <= {str(ram)}
            and {n + u for n, u in re.findall(r"\b(\d+)\s*(tb|gb)\b", name)}
            <= {f"{ram}gb", part.ssd.lower()})


def _direct(page, seller, url, part, variant=None):
    item, = [item for item in _items(page) if item.get("url") == url.split("?")[0]]
    if not _matches(" ".join(item["name"].split()), part, seller):
        raise ValueError("different Mac Studio configuration")
    offer = item["offers"]
    if isinstance(offer, list):
        offer, = offer
    if seller != "Apple" and item.get("mpn", item.get("sku")) != part.sku:
        raise ValueError("incorrect manufacturer part number")
    if seller != "Apple" and offer.get("mpn", part.sku) != part.sku:
        raise ValueError("offer part number mismatch")
    shop = offer.get("seller", {}).get("name", "Apple" if seller == "Apple" else "")
    if seller == "Abt" and offer.get("seller") == {"@id": "https://www.abt.com/#organization"}:
        shop = "Abt Electronics"
    if shop not in SELLERS[seller]:
        raise ValueError("unconfirmed seller")
    price = _price(offer)
    state = offer.get("availability", "").rsplit("/", 1)[-1]
    new = offer.get("itemCondition", "").rsplit("/", 1)[-1]
    if new and new != "NewCondition":
        raise ValueError("condition is not new")
    known, stock = state in {"InStock", "OutOfStock", "SoldOut"}, state == "InStock"
    if variant is not None:
        if (variant["sku"] != part.sku or variant["available"] is not stock or not known
                or float(variant["price"]) != price or offer.get("sku") != part.sku
                or offer.get("url") != f"{url}?variant={variant['id']}"):
            raise ValueError("product and catalog disagree")
    elif offer.get("url", url) not in (url, url.split("?")[0]):
        raise ValueError("different offer URL")
    return dict(title=part.title, url=url, seller=seller, price=price, storage=part.ssd,
                gpu_cores=CHIPS[part.chip][1], stock_known=known, in_stock=stock,
                condition="new" if new or seller == "Apple" else "",
                delivery=_delivery(offer, seller) if stock else "")


def _catalog(page, issues):
    matches = {p.expercom_name: p for p in PARTS if p.sku != "Z1U5000TM"}
    products = json.loads(page)["products"]
    if not any("Mac Studio" in item["title"] for item in products):
        raise ValueError("no Mac Studio catalog")
    for item in products:
        part = matches.get(item["title"])
        if not part:
            continue
        if re.fullmatch(r"[a-z0-9-]+", item.get("handle", "")) and len(item.get("variants", [])) == 1:
            variant, = item["variants"]
            yield part, "https://expercom.com/products/" + item["handle"], variant
        else:
            issues.append(f"Expercom {part.sku}: ambiguous product page or variants.")


def _guide(page):
    """Only the manufacturer's exact configuration and a retailer-specific price."""
    by_name = {p.guide_name: p for p in PARTS}
    observed = datetime.now(ZoneInfo("America/Los_Angeles")).isoformat(timespec="seconds")
    for item in _items(page):
        part = by_name.get(item.get("name"))
        if not part or any(item.get(k, part.sku) != part.sku for k in ("mpn", "sku")):
            continue
        for offer in item.get("offers", {}).get("offers", []):
            seller = {"B&H Photo": "B&H", "Adorama": "Adorama"}.get(offer.get("seller", {}).get("name"))
            url = part.urls().get(seller)
            if not url or offer.get("itemCondition", "").rsplit("/", 1)[-1] != "NewCondition":
                continue
            yield dict(title=part.title, seller=seller, url=url, price=_price(offer),
                       storage=part.ssd, gpu_cores=CHIPS[part.chip][1], quote_source="AppleInsider",
                       observed=observed, stock_known=False, in_stock=False, condition="", delivery="")


def _shop(fetch, seller):
    rows, issues = [], []
    if seller == "AppleInsider":
        for guide in GUIDES:
            try:
                quotes = list(_guide(fetch(guide)))
                if not quotes:
                    raise ValueError("no exact price references")
                rows.extend(quotes)
            except Exception as exc:
                issues.append(f"AppleInsider {guide.rsplit('/', 1)[-1]}: {exc}")
        return rows, issues
    try:
        if seller == "Expercom":
            pages = list(_catalog(fetch(EXPERCOM), issues))
        else:
            # apple.scan already checks the 8TB M5 Ultra at Apple and Expercom.
            pages = [(p, p.urls()[seller], None) for p in PARTS if seller in p.urls()
                     and not (seller == "Apple" and p.sku == "Z1U5000TM")]
        for part, url, variant in pages:
            try:
                rows.append(_direct(fetch(url), seller, url, part, variant))
            except HTTPError as exc:
                exc.close()
                if exc.code not in (404, 410):
                    raise
                issues.append(f"{seller} {part.sku}: product page missing.")
            except OSError:
                raise  # Stop this retailer after a block or timeout.
            except Exception as exc:
                issues.append(f"{seller} {part.sku}: {exc}")
    except Exception as exc:
        issues.append(f"{seller} Mac Studio: {exc}. Remaining checks for this store skipped.")
    unknown = sum(not r["stock_known"] or (r["in_stock"] and not (r["delivery"] and r["condition"]))
                  for r in rows)
    if unknown:
        issues.append(f"{seller}: {unknown} Mac Studio prices without confirmed stock or fulfillment.")
    return rows, issues


def scan(fetch):
    rows, issues = [], []
    with ThreadPoolExecutor(max_workers=5) as pool:
        for items, notes in pool.map(lambda seller: _shop(fetch, seller), [*SELLERS, "AppleInsider"]):
            rows.extend(items)
            issues.extend(notes)
    return rows, issues
