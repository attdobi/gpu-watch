"""Build the public page from retail facts only. Never serialize the local report."""
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from .comparison import HOSTS, price_links, product_link, store_prices, STORE_STYLE
from .config import CONFIG
from .stores import PICKUP_STORES
from .value import GPU_SPECS, PEAK, RADEON_SPECS, value_limit

TEMPLATE = Path(__file__).with_name("public.html")
REASONS = {"Above limit", "Delivery unverified", "Seller or condition unverified",
           "Santa Clara pickup unverified", "Unavailable", "Stock unverified", "Comparison only"}
MODELS = [(name, gb) for name, gb, _ in GPU_SPECS + RADEON_SPECS] + [
    ("Mac Studio M5 Ultra", 512), ("Mac Studio M5 Ultra", 256)]
ARROW = '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13 13 3M4 3h9v9" stroke="currentColor" stroke-width="1.6" fill="none"/></svg>'


def status(row):
    if row.get("quote_source") or row.get("stock_known") is not True or type(row.get("in_stock")) is not bool:
        return "Stock unverified"
    if not row["in_stock"]:
        return "Unavailable"
    if row["model"].startswith("Radeon"):
        return "Comparison only"
    if row.get("reason") in REASONS:
        return row["reason"]
    if row.get("reason") != "" or row.get("condition") != "new" or not row.get("delivery"):
        return "Unverified"
    return "Verified"


def target(model, gb):
    if model.startswith("Radeon"):
        return None
    return CONFIG["studio_max_usd"] if model.startswith("Mac") else value_limit(gb)


def tier(row):
    if status(row) != "Verified":
        return ""
    model, gb = row["model"], row["gb"]
    if row["price"] > target(model, gb):
        return "Above MSRP" if model == "RTX 5090" else "Pass"
    if model == "RTX 5090":
        return "Hot"
    if model == "RTX PRO 6000":
        return "96 GB target"
    return "At target" if model.startswith("Mac") else "Consider"


def badge(row):
    label = tier(row) or status(row)
    style = {"Hot": "hot", "Consider": "good", "96 GB target": "good",
             "At target": "good", "Pass": "pass", "Above MSRP": "pass"}.get(label, "")
    return f'<span class="badge {style}">{label}</span>'


def item(row):
    seller = escape(row["seller"])
    label = status(row)
    extra = ""
    if label == "Verified":
        places = sorted(PICKUP_STORES.intersection(row.get("stores", [])))
        label = "Pickup in " + ", ".join(places) if places else "Fulfillment verified"
        extra = '<span class="check">✓ Verified</span>'
    title = escape(row["title"])
    url = escape(product_link(row))
    price = row["price"]
    return f"""<li data-verified="{int(bool(tier(row)))}">
        <div><div class="shop">{seller} {extra}</div>
        <a target="_blank" rel="noopener noreferrer" href="{url}">{title} {ARROW}</a>
        <div class="sub">{label}</div></div>
        <div class="cost">${price:,.2f}<div class="sub">${price / row['gb']:,.2f}/GB</div></div></li>"""


def group(key, offers):
    model, gb = key
    if model.startswith("Radeon"):
        kind = "amd"
    elif model.startswith("Mac"):
        kind = "studio"
    else:
        kind = "pro" if "PRO" in model else "geforce"
    amount = target(model, gb)
    goal = "—" if amount is None else f"${amount:,.0f}"
    peak = PEAK.get(key)
    specs = f"{gb} GB " + {"studio": "unified · 8 TB SSD", "amd": "GDDR6"}.get(kind, "GDDR7")
    if peak:
        specs += f" · {peak:,} GB/s"
    count = len(offers)
    n = sum(bool(tier(row)) for row in offers)
    count_text = f'{count} listing{"s" if count != 1 else ""}'
    if not offers:
        return f"""<div class="entry blank" data-kind="{kind}" data-n="0">
        <div class="line"><div class="id"><b>{model}</b><div class="sub">{specs}</div></div>
        <div class="cost">—</div><div class="goal">{goal}</div>
        <span class="badge">No price found</span></div></div>"""
    best = offers[0]
    price = best["price"]
    if amount is None:
        gap = f"${price / gb:,.2f}/GB"
    else:
        diff = price - amount
        gap = f'${abs(diff):,.2f} {"over" if diff > 0 else "under"}' if diff else "At target"
    if n:
        source = "Verified pickup" if best.get("stores") else "Verified offer"
    else:
        source = "Lowest direct"
    rows = "".join(item(r) for r in offers)
    return f"""<details class="entry" data-kind="{kind}" data-n="{n}">
        <summary class="line"><div class="id"><b>{model}</b><span class="count">{count_text}</span>
        <div class="sub">{specs}</div></div>
        <div class="cost">${price:,.2f}<div class="sub">{source}</div></div>
        <div class="goal">{goal}<div class="sub">{gap}</div></div>
        {badge(best)}<span class="toggle" aria-hidden="true"></span></summary>
        {price_links(key)}<ul>{rows}</ul></details>"""


def render(record):
    stamp = datetime.fromisoformat(record["checked"]).astimezone(ZoneInfo("America/Los_Angeles"))
    next_check = stamp.replace(minute=0, second=0, microsecond=0) + timedelta(hours=4 - stamp.hour % 4)
    groups = {key: [] for key in MODELS}
    for row in record["listings"]:
        key = (row["model"], row["gb"])
        if (key not in groups and not (key[0] == "Mac Studio M7 Ultra" and 0 < key[1] <= 4096)):
            continue
        if product_link(row):
            groups.setdefault(key, []).append(row)
    for rows in groups.values():
        rows.sort(key=lambda r: (not tier(r), status(r) == "Unavailable", r["price"]))
    priority = {"Hot": 0, "96 GB target": 1, "Consider": 2, "At target": 3,
                "Above MSRP": 4, "Pass": 5, "": 6}

    def sort_key(pair):
        key, rows = pair
        if not rows:
            return (7, 0)
        first = rows[0]
        return (priority[tier(first)], first["price"] / key[1] if tier(first) else 0)

    ordered = sorted(groups.items(), key=sort_key)
    all_rows = [r for _, rows in ordered for r in rows]
    verified = [r for r in all_rows if tier(r)]
    deals = [r for r in verified if priority[tier(r)] < 4]
    if deals:
        best = deals[0]
        heading = "Hot · RTX 5090" if tier(best) == "Hot" else "Verified deals at target"
        message = f'{best["model"]} · {best["gb"]} GB for ${best["price"]:,.2f} at {best["seller"]}.'
    elif verified:
        heading = "Wait for a better price"
        best = verified[0]
        gap = best["price"] - target(best["model"], best["gb"])
        message = f'The {best["gb"]} GB {best["model"]} is available at {best["seller"]} for ${best["price"]:,.2f}, ' \
                  f'${gap:,.2f} above target.'
    else:
        heading = "No verified deals" if all_rows else "No prices confirmed"
        message = "No listing met all price, availability and fulfillment checks in this scan."
    # Map errors to known retailer names, never show raw messages, local paths or delivery data.
    missing = sorted({name.split(" (")[0] for name in HOSTS
                      if any(note.startswith(name.split(" (")[0]) for note in record["issues"])})
    coverage = "Some checks were inconclusive at " + ", ".join(missing) + "." if missing else ""
    values = {
        "prices": store_prices(all_rows, record.get("references", []), interactive=True),
        "store_style": STORE_STYLE,
        "heading": escape(heading), "message": escape(message), "coverage": escape(coverage),
        "time": stamp.strftime("%b %d, %Y · %I:%M %p %Z").replace("· 0", "· "),
        "iso": stamp.isoformat(), "next": next_check.isoformat(),
        "listings": str(len(all_rows)), "verified": str(len(verified)),
        "deals": str(len(deals)), "groups": "".join(group(k, r) for k, r in ordered),
    }
    return re.sub(r"{{(\w+)}}", lambda match: values[match[1]], TEMPLATE.read_text(encoding="utf-8"))
