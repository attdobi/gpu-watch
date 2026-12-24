"""Match exact hardware, price, availability and pickup or verified shipping."""
import math
import re
from urllib.parse import urlsplit

from .config import CONFIG, POSTAL_CODE
from .stores import PICKUP_STORES
from .systems import SSD_GB, apply_system_prices, is_system, system_model
from .value import RADEON_SPECS

BAD = re.compile(r"\b(?:server|laptop|notebook|mobile|bundle|kit|tower|gaming pc|prebuilt|"
                 r"desktop pc|ryzen|intel core|refurbished|used|renewed|open.box|pre.owned|"
                 r"pre.?order|back.?order|water.?block|bracket|replacement|adapter|rental|monthly|"
                 r"external graphics|ai box|egpu|enclosure|backplate|for (?:nvidia |geforce )*rtx)\b", re.I)

PRO = {"5000": (48, 72), "5500": (84,), "6000": (96,)}
RADEON = {(name.split()[-1].lower(), gb): name for name, gb, _ in RADEON_SPECS}
LIMITS = {"RTX 5090": CONFIG["max_usd"],
          **{"RTX PRO " + m: CONFIG["pro_max_usd"] for m in PRO},
          "RTX 6000 Ada": CONFIG["pro_max_usd"] / 2,
          "RTX A6000": CONFIG["pro_max_usd"] / 2}


def memory(title):
    if "mac studio" in title.lower():
        title = SSD_GB.sub("", title)
    capacity = re.search(r"\b(\d+)\s*gb?\b", title, re.I)
    if capacity:
        return int(capacity[1])
    return 1536 if re.search(r"\b1\.5\s*tb\b", title, re.I) else 0


def model_for(title):
    title = " ".join(title.lower().replace("™", "").replace("®", "").split())
    if BAD.search(title) or re.search(r"\b(?:box only|empty box|gaming desktop|cable|riser)\b", title):
        return None
    if re.search(r"\b(?:mac studio|dgx spark|gb10)\b", title):
        return system_model(title)
    if len(set(re.findall(r"\brtx[ -]*((?:pro[ -]*|a)?\d{4})\b", title))) > 1:
        return None
    sizes = {int(x) for x in re.findall(r"\b(\d+)\s*gb?\b", title)}
    if "radeon" in title:
        # Desktop add-in cards only. Some workstation descriptions include an entire PC.
        if (len(sizes) != 1 or "rtx" in title or re.search(
                r"\b(?:for (?:amd )?radeon|pc|xeon|system|desktop|ssd|threadripper|"
                r"replacement|compatible|enclosure|cpu|cooler|waterblock|fan kit)\b", title)):
            return None
        chips = set(re.findall(r"\b[wr]\d{4}\b", title))
        match = re.search(r"\bradeon (?:ai )?pro ([wr]\d{4})\b", title)
        if match and len(chips) == 1:
            return RADEON.get((match[1], next(iter(sizes))))
        return None
    if re.search(r"\brtx[ -]*(?:pro[ -]*)?a?6000\b", title):
        if re.search(r"\b(?:xeon|threadripper|cpu|ssd|system|workstation pc|passive|cooler|heatsink|fan for|"
                     r"replacement|compatible|windows|chassis|rugged|mxm|sxm|blower for)\b", title):
            return None
        if sizes == {48} and not re.search(r"\b(?:blackwell|gddr7|quadro rtx 6000(?! ada))\b", title):
            if re.search(r"\brtx[ -]*6000[ -]+ada\b", title):
                return "RTX 6000 Ada"
            if re.search(r"\brtx[ -]*a6000\b", title) and "ada" not in title:
                return "RTX A6000"
    if re.search(r"\brtx[ -]*5090\b", title) and sizes == {32}:
        return "RTX 5090"
    model = re.search(r"\brtx[ -]*pro[ -]*(5000|5500|6000)\b", title)
    if not model or "blackwell" not in title or len(sizes) != 1 or not sizes.intersection(PRO[model[1]]):
        return None
    if model[1] == "6000" and not re.search(r"\b(?:workstation|max[- ]?q)\b", title):
        return None
    return "RTX PRO " + model[1]


def reason(row):
    if row.get("quote_source"):
        return "Price reference"
    if row.get("sold_out") or row.get("special_order") or row.get("coming_soon"):
        return "Unavailable"
    if row["stock_known"] is not True or type(row["in_stock"]) is not bool:
        return "Stock unverified"
    if not row["in_stock"]:
        return "Unavailable"
    if row["model"].startswith("Radeon"):
        return "Comparison only"
    limit = row.get("target_usd") if is_system(row["model"]) else LIMITS[row["model"]]
    if limit is None:
        return "Apple price unverified"
    if row["price"] > limit:
        return "Above limit"
    if row["condition"] != "new" or not row["seller"] or "unverified" in row["seller"].lower():
        return "Seller or condition unverified"
    delivery = row["delivery"]
    pickup = delivery.startswith("Pickup in ") and set(delivery[10:].split(", ")) <= PICKUP_STORES
    shipping = POSTAL_CODE and delivery == f"Shipping to {POSTAL_CODE}"
    if row["seller"] == "Micro Center" and delivery != "Santa Clara pickup":
        return "Santa Clara pickup unverified"
    if not (pickup or shipping or delivery == "Santa Clara pickup"):
        return "Delivery unverified"
    return ""


def classify(rows):
    results = {}
    candidates = []
    for listing in rows:
        model = model_for(listing["title"])
        price = listing["price"]
        try:
            url = urlsplit(listing["url"])
        except ValueError:
            continue
        if (not model or url.scheme != "https" or not url.hostname or url.username or
                type(price) not in (int, float) or not math.isfinite(price) or price <= 0):
            continue
        row = dict(listing, model=model, gb=memory(listing["title"]), fresh=False, stock_known=listing.get("stock_known", True))
        candidates.append(row)
    apply_system_prices(candidates)
    for row in candidates:
        model, price, url = row["model"], row["price"], urlsplit(row["url"])
        # Expercom's one-variant product feed and its price list use different URLs.
        # Only collapse links for the same fully specified Mac Studio product.
        if (model == "Mac Studio M5 Ultra" and url.hostname == "expercom.com"
                and url.path.startswith("/products/") and re.fullmatch(r"variant=\d+", url.query)
                and f"{row['gb']}gb-memory-{row['storage'].lower()}-storage" in url.path
                and any(f"-{n}-core-gpu-" in url.path and re.search(fr"\b{n}[ -]core GPU\b", row["title"], re.I)
                        for n in (64, 80))):
            row["url"] = url._replace(query="", fragment="").geturl()
        prior = results.get(row["url"])
        if prior and (prior["price"] != price or prior["gb"] != row["gb"] or prior["model"] != model
                      or prior.get("storage") != row.get("storage")
                      or (prior["stock_known"] and row["stock_known"] and prior["in_stock"] != row["in_stock"])
                      or prior.get("conflict")):
            row.update(stock_known=False, in_stock=False, delivery="", conflict=True)
        elif prior and prior["stock_known"] and not row["stock_known"]:
            continue
        row["reason"] = reason(row)
        results[row["url"]] = row
    return sorted(results.values(), key=lambda r: (bool(r["reason"]), -r["gb"], r["price"]))


def changes(rows, history):
    """Missing pages and ambiguous stock never reset an alert. A confirmed sellout does."""
    updated = history.copy()
    for row in rows:
        if row.get("quote_source"):
            row["fresh"] = False
            continue
        key = row["url"]
        if row["stock_known"] is True and row["in_stock"] is False:
            updated.pop(key, None)
        if row["reason"] or row.get("value", {}).get("tier") == "Pass":
            row["fresh"] = False
            continue
        last = history.get(key)
        row["fresh"] = last is None or row["price"] < last
        if row["fresh"]:
            updated[key] = row["price"]
    return updated
