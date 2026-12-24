"""Compare verified GPU offers against a pair of existing cards, before tax."""
from .config import CONFIG

# NVIDIA's US launch price for the desktop 32 GB card. It is never stock evidence.
MSRP_5090 = 1999
PRO_TARGET_GB = 96
PRIORITY = {"Hot": 0, "96 GB target": 1, "Consider": 2, "Above MSRP": 3, "Pass": 4}
# Manufacturer reference bandwidth, GB/s. Keep retailer-supplied values separate.
# Sources and scope are documented in README.md.
GPU_SPECS = (
    ("RTX 5090", 32, 1792),
    ("RTX PRO 6000", 96, 1792),
    ("RTX PRO 5000", 72, 1344),
    ("RTX PRO 5500", 84, 1398),
    ("RTX PRO 5000", 48, 1344),
    ("RTX 6000 Ada", 48, 960),
    ("RTX A6000", 48, 768),
)
RADEON_SPECS = (
    ("Radeon AI PRO R9700", 32, 640),
    ("Radeon PRO W7900", 48, 864),
    ("Radeon PRO W7800", 32, 576),
    ("Radeon PRO W7800", 48, 864),
    ("Radeon AI PRO R9600", 32, 640),
)
PEAK = {(name, gb): speed for name, gb, speed in GPU_SPECS}
PEAK.update({(name, gb): speed for name, gb, speed in RADEON_SPECS})
PEAK.update({("Mac Studio M5 Ultra", gb): 1200 for gb in (256, 512)})
PEAK.update({("Mac Studio M5 Max", 128): 614, ("NVIDIA DGX Spark", 128): 273})


def value_limit(gb):
    """The 96 GB budget sets a proportional price per GB for smaller PRO cards."""
    if gb == 32:
        return min(MSRP_5090, CONFIG["max_usd"])
    return CONFIG["pro_max_usd"] * gb / PRO_TARGET_GB


def compare(row, each):
    gb, price = row["gb"], row["price"]
    limit = value_limit(gb)
    if row["model"] == "RTX 5090":
        tier = "Hot" if price <= MSRP_5090 else "Above MSRP"
    elif price > limit or gb <= each:
        tier = "Pass"
    elif gb == PRO_TARGET_GB:
        tier = "96 GB target"
    else:
        tier = "Consider"
    return dict(tier=tier, usd_per_gb=round(price / gb, 2), target_usd=round(limit, 2),
                replace_both_delta_gb=gb - 2 * each, replace_one_delta_gb=gb - each,
                with_one_gb=gb + each, with_both_gb=gb + 2 * each)


def rank(offers, workstation):
    """Apply only after the existing hardware, inventory and fulfillment checks."""
    for row in offers:
        speed = PEAK.get((row["model"], row["gb"]))
        if speed:
            row["reference_gb_s"] = speed
        if not workstation:
            continue
        if not row["reason"] and row["model"].startswith("RTX "):
            row["value"] = compare(row, workstation["gb_each"])
    if not workstation:
        return offers

    def order(row):
        if "value" in row:
            return (PRIORITY[row["value"]["tier"]], row["price"] / row["gb"], -row["gb"])
        # Unified memory belongs in a separate comparison from discrete VRAM.
        return (6 if row["reason"] else 5, -row["gb"], row["price"])

    return sorted(offers, key=order)
