"""Self-contained, read-only GPU Watch snapshot. No requests until a link is opened."""
from datetime import datetime
from html import escape
from urllib.parse import urlsplit

from .value import GPU_SPECS, MSRP_5090, value_limit
from .comparison import store_prices, STORE_STYLE


def _text(value):
    return escape(str(value), quote=True)


def _timestamp(raw):
    try:
        stamp = datetime.fromisoformat(raw.replace("Z", "+00:00"))
    except (ValueError, TypeError, AttributeError):
        return _text(raw or "Time unavailable")
    zone = stamp.strftime("%z")
    if zone:
        zone = " UTC" + zone[:3] + ":" + zone[3:]
    return stamp.strftime("%b %d, %Y · %I:%M %p") + zone


def _item(offer, eligible):
    title = _text(offer["title"])
    url = offer.get("url", "").strip()
    try:
        parsed = urlsplit(url)
        safe = parsed.scheme in ("http", "https") and parsed.hostname and not parsed.username
    except ValueError:
        safe = False
    if safe:
        title = f'<a href="{_text(url)}" target="_blank" rel="noopener noreferrer">{title} <span aria-hidden="true">↗</span></a>'
    value = offer.get("value") if eligible else None
    badge = ""
    if value:
        status = value["tier"]
        badge = {"Hot": "hot", "Pass": "pass", "Above MSRP": "watch"}.get(status, "target")
    elif eligible:
        status = "New or reduced" if offer.get("fresh") else "Qualifies"
    else:
        status = offer.get("reason") or "Unverified"
    proof = offer.get("delivery") if eligible else None
    detail = f'<div class="delivery">{_text(proof)}</div>' if proof else ""
    reference = offer.get("reference_gb_s")
    listed = offer.get("bandwidth_gb_s")
    if reference or listed:
        label = "Peak memory bandwidth" if reference else "Seller memory bandwidth"
        extra = f' · Seller lists {listed:,g} GB/s' if reference and listed and listed != reference else ""
        detail += f'<div class="delivery">{label} · {reference or listed:,g} GB/s{extra}</div>'
    if value:
        delta = value["replace_both_delta_gb"]
        change = f"{delta:+d} GB" if delta else "same total VRAM"
        detail += (f'<div class="delivery">${value["usd_per_gb"]:,.2f}/GB · '
                   f'{change} replacing both · {value["with_one_gb"]} GB keeping one</div>')
        if status in ("Pass", "Above MSRP") and offer["price"] > value["target_usd"]:
            detail += f'<div class="delivery">${offer["price"] - value["target_usd"]:,.2f} above target</div>'
        if offer.get("fresh"):
            detail += '<div class="delivery">New or reduced</div>'
    price = f'${offer["price"]:,.2f}'
    return f"""<li class="listing {badge}">
        <div class="product"><div class="seller">{_text(offer.get("seller") or "Seller unknown")}</div>
        <div class="name">{title}</div>{detail}</div>
        <div class="price">{price}</div>
        <div class="status">{_text(status)}</div>
    </li>"""


def _group(offers, eligible):
    if eligible and any("value" in row for row in offers):
        return '<ul class="ranked">' + "".join(_item(row, True) for row in offers) + '</ul>'
    grouped = {}
    for offer in offers:
        grouped.setdefault(offer.get("model") or "Other listings", []).append(offer)
    sections = []
    for model, items in grouped.items():
        rows = "".join(_item(i, eligible) for i in sorted(items, key=lambda r: (-r.get("gb", 0), r["price"])))
        sections.append(f'<h3>{_text(model)} <small>{len(items)}</small></h3><ul>{rows}</ul>')
    return "".join(sections)


def _comparison(workstation):
    each = workstation["gb_each"]
    layout = workstation.get("slot_layout")
    slots = f'<p>Reported slots · {_text(layout)} · Simultaneous lane widths unverified</p>' if layout else ""
    speed = workstation.get("peak_gb_s")
    baseline = f' · {_text(speed)} GB/s per card' if speed else ""
    rows = ""
    for name, gb, peak in GPU_SPECS:
        rows += (f'<tr><th scope="row">{name}<span>{peak:,} GB/s</span></th><td>{gb} GB</td><td>{gb + each} GB</td>'
                 f'<td>{gb + 2 * each} GB</td><td>${value_limit(gb):,.0f}</td></tr>')
    return f"""<section class="compare"><h2>Upgrade paths</h2>
    <p>Current setup · 2 × {_text(workstation["card"])} · {each} GB each · {each * 2} GB combined{baseline}</p>{slots}
    <div class="matrix"><table><thead><tr><th>New GPU</th><th>Alone</th><th>Keep one</th>
    <th>Keep both*</th><th>Target</th></tr></thead><tbody>{rows}</tbody></table></div>
    <p><strong>Hot</strong> means a verified RTX 5090 at or below its ${MSRP_5090:,} US MSRP.
    PRO targets use the same cost per GB as the 96 GB budget. A <strong>Pass</strong> stays visible without an alert.</p>
    <p>*Keeping both requires a third usable slot, clearance, cooling and power. Memory stays separate on each card.
    GB/s shows peak on-card bandwidth. PCIe speed affects transfers between devices.</p>
    <div class="workloads">
    <div><strong>One large model</strong><p>Use the largest card first. Leave room for context.
    Split layers only if needed, preferably over the fastest links.</p></div>
    <div><strong>Three independent models</strong><p>Fit each model to its own GPU. A card on x8 can
    run a separate model with little traffic between GPUs.</p></div></div></section>"""


def render(data: dict) -> str:
    deals, passes, observations = [], [], []
    for item in data["offers"]:
        eligible = (item.get("reason") == "" and item.get("in_stock") is True
                    and item.get("stock_known", True) is True and bool(item.get("delivery")))
        if not eligible:
            observations.append(item)
        elif item.get("value", {}).get("tier") == "Pass":
            passes.append(item)
        else:
            deals.append(item)
    issues = data["issues"]
    notes = ""
    if issues:
        messages = "".join(f"<li>{_text(line)}</li>" for line in issues)
        notes = f"""<details><summary>Coverage notes ({len(issues)})</summary>
            <p>Some prices or availability could not be verified.</p><ul>{messages}</ul></details>"""
    if deals and deals[0].get("value", {}).get("tier") == "Hot":
        headline = "Hot · RTX 5090 at MSRP or less"
        description = "Verified stock and fulfillment. Confirm the pre-tax price before ordering."
    elif deals and all(row.get("value", {}).get("tier") == "Above MSRP" for row in deals):
        headline = "RTX 5090 above MSRP"
        count = f'{len(deals)} qualifying {"offer" if len(deals) == 1 else "offers"}'
        description = f"{count} within your alert limit. Wait for ${MSRP_5090:,} or less for a Hot deal."
    elif deals:
        headline = f'{len(deals)} qualifying {"offer" if len(deals) == 1 else "offers"}'
        description = "Verified listings within your pre-tax limits. Check the final price and delivery with the seller."
    elif passes:
        headline = "Wait for a better price"
        description = "The verified stock below is poor value for your workstation. No deal alert."
    elif observations:
        headline = "No verified deals"
        description = "The listings below did not pass every check for an alert."
    else:
        headline = "No listings to display"
        description = "This check returned no matching prices. Retailer availability remains unconfirmed."
    description_pass = "<h3>For comparison only</h3>" if passes and deals else ""
    description_pass += _group(passes, True)
    comparison = _comparison(data["workstation"]) if data.get("workstation") else ""
    prices = store_prices(data["offers"], data.get("references", []), data.get("marketplace", []))
    secondary = ""
    if observations:
        secondary = f"""<section><h2>Price observations <span>{len(observations)}</span></h2>
        <p>Listed prices in USD. These listings do not trigger alerts.</p>{_group(observations, False)}</section>"""
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>GPU Watch · Local report</title><style>{_STYLE}{STORE_STYLE}</style></head>
<body><header><div class="bar">
<div class="brand"><svg width="32" height="32" viewBox="0 0 32 32" fill="none" aria-hidden="true">
<rect width="32" height="32" rx="8" fill="#b3f4d3"/>
<path d="M10 5v4m6-4v4m6-4v4M5 10h4m-4 6h4m-4 6h4m14-12h4m-4 6h4m-4 6h4M10 23v4m6-4v4m6-4v4" stroke="#163d38" stroke-width="2"/>
<rect x="8" y="8" width="16" height="16" rx="2" stroke="#163d38" stroke-width="2"/>
<path d="m11 17 3-3 3 3 4-5" stroke="#163d38" stroke-width="2"/></svg>GPU Watch</div>
<div class="time">Local report <time>{_timestamp(data["timestamp"])}</time></div></div></header>
<main><section class="eligible"><div class="eyebrow">Best value today</div><h1>{headline}</h1><p>{description}</p>
{_group(deals, True)}{description_pass}</section>{prices}{comparison}{notes}{secondary}
<footer>GPU Watch · Mac mini · Snapshot at check time</footer></main></body></html>"""


_STYLE = """
*{box-sizing:border-box}
:root{font-family:-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;color:#162a30;background:#f5f7f7}
body,h1,h2,h3,p,ul{margin:0}
header{background:#113233;color:white}
main,.bar{width:min(1024px,91%);margin:auto}
.bar,.brand{display:flex;align-items:center;gap:12px}
.bar{justify-content:space-between;padding:22px 0}
.brand{font-weight:720;letter-spacing:-.6px;font-size:23px}
.time{text-align:right;color:#bce2d3;font-size:12px;line-height:1.6}
time{display:block;color:white;font-size:14px;font-variant-numeric:tabular-nums}
section{margin:38px 0}
h1{font-size:clamp(30px,5vw,44px);letter-spacing:-.045em;line-height:1.1}
h2{font-size:26px;letter-spacing:-.03em}
h2 span{color:#647575;font-size:18px;margin-left:4px}
p{color:#506368;font-size:15px;line-height:1.5;margin-top:8px}
h3{display:flex;align-items:center;gap:9px;margin:25px 0 10px;font-size:17px;letter-spacing:-.015em}
small{font-size:12px;border-radius:12px;padding:2px 7px;background:#e1e9e9;color:#365457}
section ul{list-style:none;padding:0;background:white;border:1px solid #d7e2df;border-radius:12px;overflow:hidden}
.listing{display:grid;align-items:center;gap:24px;grid-template-columns:minmax(0,1fr) 116px 190px;padding:18px 21px}
.listing+.listing{border-top:1px solid #e3eaea}
.eligible ul{border-color:#afd9c8}
.eligible .listing{box-shadow:inset 4px 0 #129764}
.product,.status,details{overflow-wrap:anywhere}
.name{font-size:15px;line-height:1.45;font-weight:550}
.seller,.delivery{color:#586c70;font-size:13px;line-height:1.45}
.seller{margin-bottom:4px}
.delivery{margin-top:5px}
a{color:#153e48;text-decoration:none}
a span,a:hover{color:#067461}
a:hover{text-decoration:underline}
:focus-visible{outline:3px solid #009572;outline-offset:2px}
.price{text-align:right;font-weight:650;font-size:18px;font-variant-numeric:tabular-nums;letter-spacing:-.015em}
.status{font-size:13px;color:#53636a;text-align:right;line-height:1.45}
.eligible .status{color:#065b40;background:#dbf6e8;border-radius:5px;padding:5px 8px;font-weight:650;justify-self:end}
.eligible .ranked{margin-top:16px;border-color:#d7e2df}
.eligible .hot{box-shadow:inset 4px 0 #de5821}
.hot .status{color:#fff;background:#b63b0a}
.eligible .pass,.eligible .watch{box-shadow:inset 4px 0 #a2adb2}
.pass .status,.watch .status{background:#edf0f2;color:#455661}
.compare p{font-size:14px}
.eyebrow{font-size:12px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:#426560;margin-bottom:9px}
.workloads{display:grid;grid-template-columns:1fr 1fr;gap:14px;margin-top:18px}
.workloads div{background:#e7efee;border-radius:10px;padding:16px 18px;font-size:15px}
.workloads p{margin-top:5px}
.matrix{background:white;border-radius:12px;border:1px solid #d7e2df;overflow:auto;margin:15px 0}
table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums;font-size:14px}
td,th{padding:11px 18px;text-align:right}
th:first-child{text-align:left}
thead{background:#e5eeec;color:#375852;font-size:13px}
tbody tr+tr{border-top:1px solid #e3eaea}
th span{display:block;font-size:12px;font-weight:450;color:#546b6f;margin-top:2px}
td:last-child{font-weight:650}
details{background:#fff7e8;color:#6c4812;border:1px solid #eadabc;border-radius:10px;padding:14px 18px;font-size:14px}
summary{font-weight:650;cursor:pointer}
details p{color:inherit}
details ul{padding:8px 0 0 20px;line-height:1.5}
details li+li{margin-top:5px}
footer{padding:20px 0 32px;border-top:1px solid #d4dfdd;font-size:13px;color:#52636b}
@media(max-width:740px){
.workloads{grid-template-columns:1fr}
td,th{padding:10px 3px;font-size:12px}
th:first-child{padding-left:8px}
td:last-child,th:last-child{padding-right:8px}
.bar{display:block;padding:17px 0}
.time{text-align:left;margin-top:10px}
time{display:inline;margin-left:5px;font-size:12px}
section{margin:26px 0}
.listing{grid-template-columns:auto minmax(0,1fr);gap:12px;padding:16px}
.product{grid-column:1/-1}
.price{text-align:left;font-size:17px}
.status{font-size:12px}
}
@media print{body{background:white}header{color:#153e48;background:white}.time,time{color:#153e48}.listing{break-inside:avoid}}
"""
