"""Match complete computers by chip, memory, GPU cores and SSD before pricing."""
from decimal import Decimal, ROUND_DOWN
import re
from urllib.parse import urlsplit

from .config import CONFIG

SPARK = "NVIDIA DGX Spark"
GB10 = {
    SPARK: ("4TB", "1TB"),
    "ASUS Ascent GX10": ("1TB", "2TB", "4TB"),
    "Gigabyte AI TOP ATOM": ("4TB",),
    "MSI EdgeXpert": ("4TB",),
}
MACS = {
    "Mac Studio M5 Max": (128, (40,), ("512GB", "1TB", "2TB", "4TB", "8TB")),
    "Mac Studio M4 Max": (128, (40,), ("512GB", "1TB", "2TB", "4TB", "8TB")),
    "Mac Studio M5 Ultra": (512, (80,), ("1TB", "2TB", "4TB", "8TB", "16TB")),
    "Mac Studio M3 Ultra": (512, (80,), ("1TB", "2TB", "4TB", "8TB", "16TB")),
}
# Retired configurations only. US Apple list column, not reseller prices,
# https://prices.appleinsider.com/mac-studio-2025, reviewed 2026-12-24.
LAST_APPLE_USD = {
    "Mac Studio M4 Max": {"512GB": 3499, "1TB": 3699, "2TB": 4099, "4TB": 4699, "8TB": 5899},
    "Mac Studio M3 Ultra": {"1TB": 9499, "2TB": 9899, "4TB": 10499, "8TB": 11699, "16TB": 14099},
}
SSD_GB = re.compile(r"\b512\s*gb\s+(?:ssd|storage|nvme)\b", re.I)
ACCESSORY = re.compile(
    r"\b(?:case|cover|stand|dock|hub|bracket|mount|accessory|upgrade|compatible|replacement|caddy|"
    r"expansion|sleeve|skin|rack|charger|cooler|for (?:apple |nvidia )?(?:mac|dgx)|dual system|two.pack)\b", re.I)


def storage(title):
    sizes = {n + "TB" for n in re.findall(r"\b(\d+)\s*tb\b", title, re.I)}
    if SSD_GB.search(title):
        sizes.add("512GB")
    return next(iter(sizes)) if len(sizes) == 1 else ""


def gpu_cores(title):
    counts = set(re.findall(r"\b(\d+)[ -]core gpu\b", title, re.I))
    return next(iter(counts)) if len(counts) == 1 else ""


def system_model(title):
    """Input is lowercase. Do not mistake a 512GB SSD for 512GB of RAM."""
    if ACCESSORY.search(title) or re.search(r"\b(?:rtx|radeon|laptop|macbook)\b", title):
        return None
    sizes = {int(n) for n in re.findall(r"\b(\d+)\s*gb?\b", SSD_GB.sub("", title))}
    drive = storage(title)
    if "mac studio" in title:
        chips = re.findall(r"\bm\d+ (?:max|ultra|pro)\b", title)
        if len(set(chips)) != 1 or re.search(r"\b(?:gb10|dgx)\b", title):
            return None
        cores = gpu_cores(title)
        if chips[0] == "m7 ultra" and re.search(r"\b8\s*tb\b", title):
            return "Mac Studio M7 Ultra"
        if chips[0] == "m5 ultra" and sizes == {256} and drive == "8TB" and cores in ("64", "80"):
            return "Mac Studio M5 Ultra"
        for model, (gb, counts, ssds) in MACS.items():
            if (model.removeprefix("Mac Studio ").lower() == chips[0] and sizes == {gb} and drive in ssds
                    and cores and int(cores) in counts):
                return model
        return None
    if sizes != {128} or not drive:
        return None
    matches = [name for name in GB10 if name.lower() in title]
    if len(matches) == 1 and drive in GB10[matches[0]]:
        if matches[0] == SPARK or re.search(r"\bgb10\b", title):
            return matches[0]
    return None


def is_system(model):
    return model.startswith("Mac Studio") or model in GB10


def discounted_mac(model, gb, ssd):
    # Keep the established 8 TB M5 Ultra and M7 Ultra watches unchanged.
    return model in MACS and gb in (128, 512) and not (model == "Mac Studio M5 Ultra" and ssd == "8TB")


def system_target(model, gb, ssd, apple_price=None):
    if model in GB10:
        return CONFIG["gb10_max_usd"]
    limit = CONFIG["studio_max_usd"]
    if not discounted_mac(model, gb, ssd):
        return limit
    if not apple_price:
        return None
    # Never round a fractional cent up through the minimum discount.
    fraction = (100 - Decimal(str(CONFIG["studio_discount_percent"]))) / 100
    return min(limit, float((Decimal(str(apple_price)) * fraction).quantize(Decimal(".01"), rounding=ROUND_DOWN)))


def _key(row):
    return row["model"], row["gb"], gpu_cores(row["title"]), storage(row["title"])


def apply_system_prices(rows):
    """Use a matching US Apple price. Ignore reseller quotes and prior scans."""
    prices = {}
    for row in rows:
        if row["seller"] != "Apple" or row.get("quote_source") or not row["model"].startswith("Mac Studio"):
            continue
        url = urlsplit(row["url"])
        if url.netloc == "www.apple.com" and url.path.startswith("/shop/buy-mac/mac-studio/"):
            prices.setdefault(_key(row), set()).add(row["price"])
    for row in rows:
        model = row["model"]
        if not is_system(model):
            continue
        key = _key(row)
        row["storage"] = key[3]
        choices = prices.get(key, set())
        reference = next(iter(choices)) if len(choices) == 1 else None
        if not choices and model in LAST_APPLE_USD:
            reference = LAST_APPLE_USD[model].get(key[3])
        if reference:
            row["apple_usd"] = reference
        else:
            row.pop("apple_usd", None)
        row["target_usd"] = system_target(model, row["gb"], key[3], reference)
