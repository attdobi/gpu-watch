"""Build the public page from retail facts only. Never serialize the local report."""
from datetime import datetime, timedelta
from html import escape
from pathlib import Path
import re

from .comparison import (HOSTS, NAMES, PACIFIC, SOURCE_NOTE, STORE_STYLE, UNAVAILABLE,
                         configuration, mac_parts, models, offer_order, panel_id, product_link, status, store_grid)
from .config import CONFIG
from .systems import GB10, LAST_APPLE_USD, discounted_mac, is_system, system_target
from .stores import PICKUP_STORES
from .value import PEAK, value_limit

TEMPLATE = Path(__file__).with_name("public.html")
MODELS = dict(models())
ARROW = '<svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true"><path d="M3 13 13 3M4 3h9v9" stroke="currentColor" stroke-width="1.6" fill="none"/></svg>'


def target(model, gb, edition="", row=None):
    if model.startswith("Radeon"):
        return None
    if is_system(model):
        if row and "target_usd" in row:
            return row["target_usd"]
        ssd = mac_parts(edition)[1]
        return system_target(model, gb, ssd, LAST_APPLE_USD.get(model, {}).get(ssd))
    return value_limit(gb)


def tier(row):
    if status(row) != "Verified":
        return ""
    model, gb = row["model"], row["gb"]
    if is_system(model):
        if model in GB10 or discounted_mac(model, gb, row.get("storage", "8TB")):
            return "System deal"
        return "Within budget"
    if row["price"] > target(model, gb):
        return "Above MSRP" if model == "RTX 5090" else "Pass"
    if model == "RTX 5090":
        return "Hot"
    if model == "RTX PRO 6000":
        return "96 GB target"
    return "Consider"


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
    if is_system(model):
        if tier(best):
            return (1.5 if tier(best) == "System deal" else 3, -gb, price)
        goal = best.get("target_usd")
        return (4 if goal and price <= goal else 5, price / goal if goal else float("inf"), -gb)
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
             "Within budget": "good", "System deal": "good", "Pass": "pass", "Above MSRP": "pass"}.get(label, "")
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
    if goal is None and row["model"].startswith("Mac"):
        return "", "Price only", "No Apple match"
    if goal is None:
        return "", "Compare only", "No target"
    if state == "Verified":
        state = "Verified pickup" if "pickup" in row["delivery"].lower() else "Verified shipping"
    if row["seller"] == "Apple" and not tier(row):
        return "", "Price only", "Configured price"
    if row["price"] > goal:
        return "pass", "Not worth it", state
    if tier(row) == "System deal":
        return "good", "System deal", state
    if worth_it(row):
        return "good", "Worth it", state
    if tier(row):
        return "", "Within budget", state
    return "watch", "Check store", state


def group(key, offers, quotes=(), marketplace=()):
    model, gb, edition = key
    if model.startswith("Radeon"):
        kind = "amd"
    elif model.startswith("Mac"):
        kind = "studio"
    elif model in GB10:
        kind = "gb10"
    else:
        kind = "geforce" if model == "RTX 5090" else "pro"
    name = model + (f" {edition}" if kind == "pro" and edition else "")
    ram = "GDDR6" if kind == "amd" or model in ("RTX A6000", "RTX 6000 Ada") else "GDDR7"
    specs = f"{gb} GB {ram}"
    if is_system(model):
        cores, ssd = mac_parts(edition) if kind == "studio" else ("", edition.upper())
        if cores:
            name += f" · {cores}-core GPU"
        specs = f"{gb} GB unified · {ssd[:-2]} {ssd[-2:]} SSD"
    peak = PEAK.get((model, gb))
    if peak:
        specs += f" · {peak:,} GB/s"

    # Only fill missing comparisons with a dated price. It never enters the ranking.
    best = offers[0] if offers else min(quotes, key=offer_order, default=None)
    amount = target(*key, best)
    style, decision, evidence = verdict(best, amount)
    if not best and marketplace:
        decision, evidence = "Check eBay", "Listing in stores"
    price, seller, gap = "—", "", ""
    goal = "—" if amount is None else money(amount)
    if best:
        price = money(best["price"])
        seller = escape(NAMES.get(best["seller"], best["seller"]))
        if amount is None and kind == "amd":
            gap = f'${best["price"] / gb:,.2f}/GB'
        elif amount is not None and status(best) not in UNAVAILABLE and not best.get("quote_source"):
            gap = difference(best["price"], amount)
            if not is_system(model):
                specs += f' · ${best["price"] / gb:,.2f}/GB'
        if kind == "studio" and best.get("apple_usd") and discounted_mac(model, gb, ssd):
            label = "Original Apple price" if model in LAST_APPLE_USD else "Apple price"
            gap = f'{label} {money(best["apple_usd"])}'
    count = len(offers)
    n = sum(bool(tier(row)) for row in offers)
    count_text = f'{count} listing{"s" if count != 1 else ""}' if count else ""
    rows = "".join(item(r) for r in offers)
    grid = store_grid(key, [*offers, *quotes], best, marketplace)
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
        if row["seller"] != "eBay" and not row.get("quote_source") and product_link(row):
            groups.setdefault(key, []).append(row)
    references = {}
    marketplace = {}
    for row in record.get("marketplace", []):
        if row["seller"] == "eBay" and product_link(row):
            marketplace.setdefault(configuration(row), []).append(row)
    for row in record.get("references", []):
        if row["seller"] != "eBay" and row.get("quote_source") and row.get("observed") and product_link(row):
            references.setdefault(configuration(row), []).append(row)
    for rows in groups.values():
        rows.sort(key=offer_order)
    ordered = sorted(groups.items(), key=rank_model)
    all_rows = [r for _, rows in ordered for r in rows]
    verified = [r for r in all_rows if tier(r)]
    gpus = [r for r in verified if r["model"].startswith("RTX")]
    heading, message, pick, links = headline(gpus, bool(all_rows or references))
    # Map errors to known retailer names, never show raw messages, local paths or delivery data.
    missing = sorted({name.split(" (")[0] for name in (*HOSTS, "eBay", "AppleInsider")
                      if any(note.startswith(name.split(" (")[0]) for note in record["issues"])})
    coverage = "Some checks were inconclusive at " + ", ".join(map(escape, missing)) + "." if missing else ""
    deals = sum(bool(rows) and worth_it(rows[0]) for _, rows in ordered)
    systems = [rows[0] for _, rows in ordered if rows and is_system(rows[0]["model"]) and tier(rows[0])]
    system_pick = ""
    if systems:
        first = systems[0]
        key = configuration(first)
        if not gpus:
            heading = "No verified deals on GPUs"
        elif not worth_it(gpus[0]):
            heading = "Wait for a better price on GPUs"
        if key in MODELS:
            system_pick = (f'<a class="system-pick" href="#{panel_id(key)}">{tier(first)} · '
                           f'{MODELS[key]} · {money(first["price"])} ↓</a>')
    values = {
        "store_style": STORE_STYLE, "source_note": SOURCE_NOTE,
        "heading": escape(heading), "message": message, "coverage": coverage,
        "system_pick": system_pick, "gb10_target": money(CONFIG["gb10_max_usd"]),
        "discount": str(CONFIG["studio_discount_percent"]), "studio_cap": money(CONFIG["studio_max_usd"]),
        "pick": pick, "links": links,
        "time": stamp.strftime("%b %d, %Y · %I:%M %p %Z").replace("· 0", "· "),
        "iso": stamp.isoformat(), "next": next_check.isoformat(),
        "listings": str(len(all_rows)), "verified": str(len(verified)),
        "deals": str(deals), "deal_label": "GPU deal" if deals == 1 else "GPU deals",
        "listing_label": "listing" if len(all_rows) == 1 else "listings",
        "geforce_target": money(target("RTX 5090", 32)),
        "groups": "".join(group(k, rows, references.get(k, []), marketplace.get(k, [])) for k, rows in ordered),
    }
    return re.sub(r"{{(\w+)}}", lambda match: values[match[1]], TEMPLATE.read_text(encoding="utf-8"))
