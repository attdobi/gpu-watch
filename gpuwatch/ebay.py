"""Small, current eBay listing samples via the public BuyAIGear API.

Display the listing's affiliate click_url unchanged. Never request it, archive
these observations, or use them for alerts, ranking or market statistics.
https://buyaigear.com/agents#links and https://buyaigear.com/terms (section 8)
"""
from datetime import datetime, timedelta, timezone
import json
import math
import re

from .policy import memory, model_for
from .systems import MACS, SPARK, is_system, storage

SOURCE = "BuyAIGear"
API = "https://buyaigear.com/api/v1/products/"
CLICK = re.compile(r"https://buyaigear\.com/go/l/([0-9a-f]{20})\?c=api")
PRODUCTS = {
    "rtx-pro-6000-blackwell": ("RTX PRO 6000", 96),
    "rtx-6000-ada": ("RTX 6000 Ada", 48),
    "rtx-a6000": ("RTX A6000", 48),
    "rtx-5090": ("RTX 5090", 32),
    "rtx-pro-5000-blackwell": ("RTX PRO 5000", 48),
    "dgx-spark": (SPARK, 128),
    "asus-ascent-gx10": ("ASUS Ascent GX10", 128),
    "gigabyte-ai-top-atom": ("Gigabyte AI TOP ATOM", 128),
    "msi-edgexpert": ("MSI EdgeXpert", 128),
    "mac-studio-m5-ultra-256gb": ("Mac Studio M5 Ultra", 256),
    **{f"{model.lower().replace(' ', '-')}-{spec[0]}gb": (model, spec[0])
       for model, spec in MACS.items()},
}
FEEDBACK, POSITIVE, LIMIT = 100, 99, 5
QUERY = (f"?condition=new&min_seller_feedback={FEEDBACK}&min_seller_positive={POSITIVE}"
         f"&sort=price&limit={LIMIT}")
MAX_Q = re.compile(r"\bmax[- ]?q\b", re.I)
EXCLUDE = re.compile(
    r"\b(?:parts?|repair|broken|damaged|defective|as.is|refurb\w*|reconditioned|pre.?sale|"
    r"unsealed|unopened box only|open[ -]?box|like new|no warranty|untested|not working|"
    r"auction|deposit|read desc\w*|empty|accessor\w*|packaging only|invoice|receipt|"
    r"replica|display only|box only|lot(?: of)?|pair|dual gpu|two units|[2-9]\s*x|"
    r"cooling|backplate|heatsink|cooler|housing|shell|waterblock|bridge|expansion|"
    r"barebone\w*|(?:no|without) (?:ram|gpu|ssd)|edu|engineering sample|spares?|"
    r"presale|not included|only box|broken seal|repaste|non.?working|"
    r"for (?:PNY|Apple|ASUS|Gigabyte|MSI|NVIDIA|DGX|RTX|Mac|GeForce))\b", re.I)


def valid_link(url):
    return isinstance(url, str) and CLICK.fullmatch(url) is not None


def _date(value):
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("missing observation time zone")
    return stamp


def _matches(title, slug, disk):
    model, gb = PRODUCTS[slug]
    if (not isinstance(title, str) or EXCLUDE.search(title) or model_for(title) != model
            or memory(title) != gb):
        return False
    if is_system(model):
        # The feed's capacity comes from the title. Require agreement with the
        # exact SSD in GPU Watch, never infer missing RAM or cores from the slug.
        size = storage(title)
        if not size:
            return False
        expected = 512 if size == "512GB" else int(size[:-2]) * 1000
        return type(disk) is int and disk == expected
    if disk is not None or re.search(r"\b(?:PC|CPU|SSD|desktop system|threadripper|xeon|"
                                     r"gaming rig|bare card box|GPU fan|RTX 5090[ -]?D)\b", title, re.I):
        return False
    if model in ("RTX 5090", "RTX PRO 6000", "RTX PRO 5000") and re.search(r"\b(?:GDDR6X?|Ada)\b", title, re.I):
        return False
    if model == "RTX PRO 6000":
        wrong = (r"\b(?:600\s*W|VCNRTXPRO6000B|900-5G144)\b" if MAX_Q.search(title)
                 else r"\b(?:300\s*W|VCNRTXPRO6000BQ|900-5G153)\b")
        if re.search(wrong, title, re.I):
            return False
    return True


def _listing(item, slug, observed, now):
    url = item["click_url"]
    if not valid_link(url) or CLICK.fullmatch(url)[1] != item["id"]:
        return
    if not isinstance(item["buying_options"], list):
        return
    options = set(item["buying_options"])
    if (item["condition_class"] != "new" or item["condition"] != "New"
            or "FIXED_PRICE" not in options or options - {"FIXED_PRICE", "BEST_OFFER"}
            or (item.get("ends_at") is not None and _date(item["ends_at"]) <= now)):
        return
    seller = item["seller"]
    positive = seller["positive_pct"]
    if (not isinstance(seller["name"], str) or not seller["name"].strip()
            or type(seller["feedback"]) is not int or seller["feedback"] < FEEDBACK
            or type(positive) not in (float, int) or not POSITIVE <= positive <= 100):
        return
    # Shipping is quoted for Portland, Oregon. Show the item price alone.
    price = item["item_usd"]
    if (type(price) not in (float, int) or not math.isfinite(price) or price <= 0
            or round(price, 2) != price or not _matches(item["title"], slug, item.get("storage_gb"))):
        return
    return dict(title=item["title"], seller="eBay", price=price, url=url,
                quote_source=SOURCE, observed=observed, stock_known=False,
                in_stock=False, delivery="", condition="")


def _parse(data, slug, now):
    stamp = _date(data["as_of"])
    if data["product"]["slug"] != slug or not timedelta() <= now - stamp <= timedelta(hours=4):
        raise ValueError("mismatched product or stale listing sample")
    if not isinstance(data["items"], list) or len(data["items"]) > LIMIT:
        raise ValueError("invalid listing sample")
    # Keep the first conforming result in the provider's price order for each
    # configuration. A bad listing does not suppress another valid listing.
    selected = {}
    for item in data["items"]:
        try:
            row = _listing(item, slug, stamp.isoformat(), now)
            if row:
                title = row["title"]
                key = storage(title) if is_system(PRODUCTS[slug][0]) else bool(MAX_Q.search(title))
                selected.setdefault(key, row)
        except (KeyError, AttributeError, ValueError, TypeError, OverflowError):
            continue
    return list(selected.values())


def scan(fetch):
    rows, issues = [], []
    queries = [(slug, "") for slug in PRODUCTS]
    # The lower-priced Max-Q edition can occupy the whole initial sample.
    queries.append(("rtx-pro-6000-blackwell", "&q=600W"))
    for slug, query in queries:
        if query and any(model_for(r["title"]) == "RTX PRO 6000" and not MAX_Q.search(r["title"]) for r in rows):
            continue
        try:
            raw = fetch(API + slug + "/listings" + QUERY + query)
        except Exception as error:
            issues.append(f"eBay via {SOURCE} {slug}: {error}. Remaining requests skipped.")
            break
        try:
            found = _parse(json.loads(raw), slug, datetime.now(timezone.utc))
            rows.extend(r for r in found if not query or re.search(r"\b600W\b", r["title"], re.I))
        except (KeyError, AttributeError, ValueError, TypeError, OverflowError) as error:
            issues.append(f"eBay via {SOURCE} {slug}: {error}")
    return rows, issues
