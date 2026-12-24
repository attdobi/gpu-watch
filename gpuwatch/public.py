"""Build the public page from retail facts only. Never serialize the local report."""
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
import re

from .comparison import (HOSTS, NAMES, PACIFIC, SOURCE_NOTE, STORE_STYLE, UNAVAILABLE,
                         configuration, models, offer_order, panel_id, product_link, status, store_grid)
from .config import CONFIG
from .stores import PICKUP_STORES
from .value import PEAK, value_limit

TEMPLATE = Path(__file__).with_name("public.html")
MODELS = dict(models())
ARROW = '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13 13 3M4 3h9v9" stroke="currentColor" stroke-width="1.6" fill="none"/></svg>'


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
    return "Within budget" if model.startswith("Mac") else "Consider"


def worth_it(row):
    # The Studio budget is a spending ceiling, not a GPU value target.
    return tier(row) in {"Hot", "96 GB target", "Consider"}


def rank_model(pair):
    """Order one direct offer per configuration, ignoring alert novelty and history."""
    (model, gb, _), rows = pair
    if not rows or status(rows[0]) in UNAVAILABLE:
        return (8 if rows else 9, -gb, 0)
    best = rows[0]
    price = best["price"]
    if worth_it(best):
        return (0 if model == "RTX 5090" else 1, -gb, price)
    if model.startswith("Mac"):
        return (3 if tier(best) else 7, -gb, price)
    if model.startswith("Radeon"):
        return (6, -gb, price)
    # A small percentage premium on a large card can be a better near miss.
    goal = target(model, gb)
    ratio = price / goal if goal > 0 else float("inf")
    if tier(best):
        return (2, ratio, -gb)
    return (4 if ratio <= 1 else 5, ratio, -gb)


def money(amount):
    return f"${amount:,.0f}" if amount == round(amount) else f"${amount:,.2f}"


def difference(price, goal):
    gap = price - goal
    if not gap:
        return "At target"
    return f'{money(abs(gap))} {"over" if gap > 0 else "under"}'


def badge(row):
    label = tier(row) or status(row)
    style = {"Hot": "hot", "Consider": "good", "96 GB target": "good",
             "Within budget": "good", "Pass": "pass", "Above MSRP": "pass"}.get(label, "")
    return f'<span class="badge {style}">{label}</span>'


def item(row):
    seller = escape(row["seller"])
    label = status(row)
    extra = ""
    if label == "Verified":
        places = sorted(PICKUP_STORES.intersection(row.get("stores", [])))
        label = "Pickup in " + ", ".join(places) if places else "Fulfillment verified"
        extra = '<span class="check">✓ Verified</span> ' + badge(row)
    title = escape(row["title"])
    url = escape(product_link(row))
    price = row["price"]
    return f"""<li data-verified="{int(bool(tier(row)))}">
        <div><div class="shop">{seller} {extra}</div>
        <a target="_blank" rel="noopener noreferrer" href="{url}">{title} {ARROW}</a>
        <div class="sub">{label}</div></div>
        <div class="cost">${price:,.2f}<div class="sub">${price / row['gb']:,.2f}/GB</div></div></li>"""


def verdict(row, goal):
    """Separate the price judgment from the evidence for availability."""
    if not row:
        return "", "No price", "Check stores"
    state = status(row)
    if row.get("quote_source"):
        stamp = datetime.fromisoformat(row["observed"])
        if stamp.tzinfo:
            stamp = stamp.astimezone(PACIFIC)
        return "", "Price only", stamp.strftime("Seen %b %d") + (" UTC" if row["quote_source"] == "StockMaid" else "")
    if state in UNAVAILABLE:
        return "", state, "No offer"
    if goal is None:
        return "", "Compare only", "No target"
    if state == "Verified":
        state = "Verified pickup" if "pickup" in row["delivery"].lower() else "Verified shipping"
    if row["seller"] == "Apple" and not tier(row):
        return "", "Price only", "Configured price"
    if row["price"] > goal:
        return "pass", "Not worth it", state
    if worth_it(row):
        return "good", "Worth it", state
    if tier(row):
        return "", "Within budget", state
    return "watch", "Check store", state


def group(key, offers, quotes=()):
    model, gb, edition = key
    if model.startswith("Radeon"):
        kind = "amd"
    elif model.startswith("Mac"):
        kind = "studio"
    else:
        kind = "pro" if "PRO" in model else "geforce"
    name = model + (f" {edition}" if kind == "pro" and edition else "")
    specs = f"{gb} GB " + {"studio": "unified · 8 TB SSD", "amd": "GDDR6"}.get(kind, "GDDR7")
    if kind == "studio" and edition:
        name += f" · {edition}-core GPU"
    peak = PEAK.get((model, gb))
    if peak:
        specs += f" · {peak:,} GB/s"

    # Only fill missing comparisons with a dated price. It never enters the ranking.
    best = offers[0] if offers else min(quotes, key=offer_order, default=None)
    amount = target(model, gb)
    style, decision, evidence = verdict(best, amount)
    price, seller, gap = "—", "", ""
    goal = "—" if amount is None else money(amount)
    if best:
        price = money(best["price"])
        seller = escape(NAMES.get(best["seller"], best["seller"]))
        if amount is None:
            gap = f'${best["price"] / gb:,.2f}/GB'
        elif status(best) not in UNAVAILABLE and not best.get("quote_source"):
            gap = difference(best["price"], amount)
            if kind != "studio":
                specs += f' · ${best["price"] / gb:,.2f}/GB'
    count = len(offers)
    n = sum(bool(tier(row)) for row in offers)
    count_text = f'{count} listing{"s" if count != 1 else ""}' if count else ""
    rows = "".join(item(r) for r in offers)
    grid = store_grid(key, [*offers, *quotes], best)
    anchor = panel_id(key)
    return f"""<details class="entry {style}" id="{anchor}" data-kind="{kind}" data-n="{n}">
        <summary class="line"><div class="id"><b>{name}</b>
        <div class="sub">{specs}</div></div>
        <div class="cost">{price}<div class="sub">{seller}</div></div>
        <div class="goal">{goal}<div class="sub">{gap}</div></div>
        <div class="decision"><span class="badge {style}">{decision}</span>
        <div class="sub">{evidence}</div></div><span class="toggle" aria-hidden="true"></span></summary>
        <div class="panel-bar"><strong>Store prices</strong>
        <a href="#{anchor}">Model link</a><a href="#today">Back to top ↑</a></div>
        {grid}
        <div class="count">{count_text}</div><ul>{rows}</ul></details>"""


def headline(verified, has_prices):
    if not verified:
        heading = "No verified deals" if has_prices else "No prices confirmed"
        return heading, "No GPU cleared the stock, seller, fulfillment and price checks in this scan.", "", ""
    best = verified[0]
    key = configuration(best)
    name = MODELS[key]
    goal = target(*key[:2])
    price = best["price"]
    seller = escape(best["seller"])
    url = escape(product_link(best))
    if worth_it(best):
        heading, decision, style = name, "Worth it", "good"
        gap = "At the target price" if price == goal else f"{money(goal - price)} below the {money(goal)} target"
        message = f"<strong>{money(price)}</strong> at {seller} · {gap}."
    else:
        heading, decision, style = "Wait for a better price", "Not worth it", "pass"
        message = (f"The closest verified offer is the {name} at {seller} for <strong>{money(price)}</strong>. "
                   f"That’s <strong>{money(price - goal)} above</strong> the {money(goal)} target.")
    verdict = f'<span class="pick {style}">{decision}</span>'
    links = (f'<a class="primary" href="#{panel_id(key)}">Compare stores ↓</a>'
             f'<a href="{url}" target="_blank" rel="noopener noreferrer">View at {seller} ↗</a>')
    return heading, message, verdict, links


def render(record):
    stamp = datetime.fromisoformat(record["checked"]).astimezone(PACIFIC)
    next_check = stamp.replace(minute=0, second=0, microsecond=0) + timedelta(hours=4 - stamp.hour % 4)
    groups = {key: [] for key in MODELS}
    for row in record["listings"]:
        key = configuration(row)
        if key not in groups and not (key[0] == "Mac Studio M7 Ultra" and 0 < key[1] <= 4096):
            continue
        if not row.get("quote_source") and product_link(row):
            groups.setdefault(key, []).append(row)
    references = {}
    for row in record.get("references", []):
        if row.get("quote_source") and row.get("observed") and product_link(row):
            references.setdefault(configuration(row), []).append(row)
    for rows in groups.values():
        rows.sort(key=offer_order)
    ordered = sorted(groups.items(), key=rank_model)
    all_rows = [r for _, rows in ordered for r in rows]
    verified = [r for r in all_rows if tier(r)]
    gpus = [r for r in verified if r["model"].startswith("RTX")]
    heading, message, pick, links = headline(gpus, bool(all_rows or references))
    # Map errors to known retailer names, never show raw messages, local paths or delivery data.
    missing = sorted({name.split(" (")[0] for name in HOSTS
                      if any(note.startswith(name.split(" (")[0]) for note in record["issues"])})
    coverage = "Some checks were inconclusive at " + ", ".join(missing) + "." if missing else ""
    deals = sum(bool(rows) and worth_it(rows[0]) for _, rows in ordered)
    values = {
        "store_style": STORE_STYLE, "source_note": SOURCE_NOTE,
        "heading": escape(heading), "message": message, "coverage": escape(coverage),
        "pick": pick, "links": links,
        "time": stamp.strftime("%b %d, %Y · %I:%M %p %Z").replace("· 0", "· "),
        "iso": stamp.isoformat(), "next": next_check.isoformat(),
        "listings": str(len(all_rows)), "verified": str(len(verified)),
        "deals": str(deals), "deal_label": "GPU deal" if deals == 1 else "GPU deals",
        "listing_label": "listing" if len(all_rows) == 1 else "listings",
        "geforce_target": money(target("RTX 5090", 32)),
        "groups": "".join(group(k, rows, references.get(k, [])) for k, rows in ordered),
    }
    return re.sub(r"{{(\w+)}}", lambda match: values[match[1]], TEMPLATE.read_text(encoding="utf-8"))
