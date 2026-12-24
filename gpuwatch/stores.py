"""Bay Area GPU listings. Require positive evidence of local stock or shipping."""
import html
import json
import re
from urllib.parse import urljoin, urlsplit

from .config import POSTAL_CODE

CENTRAL = "https://www.centralcomputer.com"
PICKUP_STORES = {"Santa Clara", "San Francisco", "San Mateo", "Sunnyvale", "East Bay"}
SEARCHES = {
    "Micro Center": "https://www.microcenter.com/search/search_results.aspx?storeid=195&Ntt=",
    "B&H": "https://www.bhphotovideo.com/c/search?sts=ma&q=",
}
CARD = re.compile(r'\b(?:RTX\s*(?:5090|A6000|6000\s+Ada|PRO\s*(?:5000|5500|6000))|'
                  r'Radeon\s+(?:AI\s+)?PRO\s+(?:R9[67]00|W7[89]00))\b', re.I)
EXCLUDE = re.compile(
    r'\b(?:server|notebook|laptop|desktop PC|chassis|bundle|software|kit|cable|'
    r'refurbished|used|open.box|rebuilt|pre.owned|cooler|water.block|non.retail)\b', re.I)
UNAVAILABLE = re.compile(
    r'\b(?:special order(?! for your convenience)|out of stock|pre.?order|back.?order|compliance approval required)\b', re.I)


def _text(markup):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", " ", markup)).split())


def _stores(markup):
    result = []
    for row in markup.split('class="Storetilte_centent_Name"')[1:]:
        row = row.partition("</li>")[0]
        name = re.search(r"<a\b[^>]*>(.*?)</a>", row, re.S)
        quantity = re.search(r'class="instock">\s*(\d+)\+?\s*<', row)
        if name and quantity and int(quantity[1]) and _text(name[1]) in PICKUP_STORES:
            result.append(_text(name[1]))
    return result


def _central_cards(page):
    # Store inventory contains nested <li> elements. Split at product boundaries.
    cards = page.split('<li class="item product product-item">')[1:]
    if not cards and "Your search returned no results" not in page:
        raise ValueError("unrecognized catalog layout")
    for card in cards:
        card = card.partition("</ol>")[0]
        anchor = re.search(r'<a class="product-item-link"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', card, re.S)
        price = re.search(r'data-price-amount="([0-9.]+)"\s+data-price-type="finalPrice"', card)
        if not (anchor and price):
            continue
        title = re.sub(r"(?<=\d)Graphics Card", " Graphics Card", _text(anchor[2]))
        url = urljoin(CENTRAL, html.unescape(anchor[1]))
        if not url.startswith(CENTRAL + "/") or not CARD.search(title) or EXCLUDE.search(title):
            continue
        if not re.search(r'graphics? card|gddr[67]', title, re.I):
            continue
        yield (dict(title=title, seller="Central Computers", price=float(price[1]),
                    url=url, in_stock=False, stock_known=False, delivery="", condition="new"), card)


def _verify_central(row, card, fetch, ships):
    # Central accepts some out-of-stock special orders via an enabled cart button.
    if UNAVAILABLE.search(_text(card)):
        return
    if not _stores(card) and ("Unavailable Online" in card or "Add to Cart" not in card):
        return
    detail = fetch(row["url"])
    meta = dict(re.findall(r'<meta property="([^"]+)" content="([^"]*)"', detail))
    if meta.get("product:availability") != "in stock":
        if "product:availability" not in meta:
            raise ValueError("missing stock metadata")
        row["stock_known"] = meta["product:availability"] == "out of stock"
        return
    if (meta.get("product:price:currency") != "USD"
            or float(meta.get("product:price:amount", "0")) != row["price"]
            or html.unescape(meta.get("og:url", "")) != row["url"]):
        raise ValueError("product page and listing disagree")
    if re.search(r'<label>\s*(Special Order|\(Out of Stock\))', detail, re.I):
        return
    bandwidth = re.search(r'\b(?:Maximum )?Memory Bandwidth\s*:?\s*(\d+(?:\.\d+)?)\s*([GT]B/s)\b',
                          _text(detail), re.I)
    if bandwidth:
        row["bandwidth_gb_s"] = float(bandwidth[1]) * (1000 if bandwidth[2].lower() == "tb/s" else 1)
    locations = _stores(detail)
    if locations:
        row["delivery"] = "Pickup in " + ", ".join(locations)
    elif (ships and '"shippingDetails":' in detail and "Add to Cart" in card
          and not re.search(r'pickup only|in.store only|no shipping|cannot ship', detail, re.I)):
        row["delivery"] = "US shipping offered under store policy. Confirm ZIP at checkout."
    row["stock_known"] = row["in_stock"] = True


def _products(node):
    if isinstance(node, list):
        for value in node:
            yield from _products(value)
    elif isinstance(node, dict):
        if node.get("@type") == "Product":
            yield node
        for key in ("@graph", "itemListElement", "item", "mainEntity"):
            yield from _products(node.get(key))


def _structured(page, seller, base):
    """Only accept structured offers with an explicit fulfillment region."""
    recognized = False
    for data in re.findall(r'<script[^>]*type="application/ld\+json"[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            obj = json.loads(data)
        except ValueError:
            continue
        for item in _products(obj):
            title = item.get("name", "")
            offers = item.get("offers")
            if not isinstance(offers, dict) or offers.get("@type") != "Offer":
                continue
            recognized = True
            if not CARD.search(title) or EXCLUDE.search(title) or UNAVAILABLE.search(title):
                continue
            if not str(offers.get("itemCondition", "")).endswith("/NewCondition"):
                continue
            if offers.get("priceCurrency") != "USD" or not offers.get("price"):
                continue
            link = item.get("url") or offers.get("url")
            if not link:
                continue
            url = urljoin(base, link)
            if urlsplit(url).netloc != urlsplit(base).netloc or not url.startswith("https://"):
                continue
            availability = str(offers.get("availability", "")).rsplit("/", 1)[-1]
            available = availability == "InStock"
            delivery = ""
            place = offers.get("availableAtOrFrom")
            if (seller == "Micro Center" and isinstance(place, dict)
                    and re.fullmatch(r"(?:Micro Center\s*[-–:]?\s*)?(?:CA - )?Santa Clara(?: Store)?",
                                     place.get("name", "").strip(), re.I)):
                delivery = "Santa Clara pickup"
            shipping = offers.get("shippingDetails")
            if isinstance(shipping, dict):
                destination = shipping.get("shippingDestination")
                if (POSTAL_CODE and isinstance(destination, dict) and not shipping.get("doesNotShip")
                        and destination.get("addressCountry") == "US"
                        and destination.get("postalCode") == POSTAL_CODE and not delivery):
                    delivery = f"Shipping to {POSTAL_CODE}"
            yield dict(title=title, seller=seller, url=url, price=float(offers["price"]),
                       delivery=delivery if available else "", in_stock=available, condition="new",
                       stock_known=availability in ("InStock", "OutOfStock", "SoldOut"))
    if not recognized:
        raise ValueError("no verifiable product offers in public response")


def scan(fetch):
    rows, issues = {}, []
    ships = False
    try:
        ships = "We ship to any address within the United States" in _text(fetch(CENTRAL + "/pickup-and-shipping"))
    except Exception as exc:
        issues.append(f"Central Computers shipping policy: {exc}")
    for query in ("5090", "rtx+pro+blackwell", "rtx+6000+ada", "rtx+a6000", "r9700", "w7900", "w7800", "r9600"):
        try:
            page = fetch(CENTRAL + "/catalogsearch/result/?q=" + query)
            for row, card in _central_cards(page):
                if row["url"] in rows:
                    continue
                rows[row["url"]] = row
                try:
                    _verify_central(row, card, fetch, ships)
                except Exception as exc:
                    issues.append(f"Central Computers {row['url']}: {exc}")
        except Exception as exc:
            issues.append(f"Central Computers {query}: {exc}")
    unverified = sum(not r["stock_known"] or (r["in_stock"] and not r["delivery"]) for r in rows.values())
    if unverified:
        issues.append(f"Central Computers: {unverified} listings without verified availability or fulfillment. No alerts for these.")
    for seller, base in SEARCHES.items():
        for query in ("RTX+5090", "RTX+PRO+Blackwell", "RTX+6000+Ada", "RTX+A6000", "Radeon+AI+PRO", "Radeon+PRO+W"):
            try:
                for row in _structured(fetch(base + query), seller, base):
                    rows[row["url"]] = row
            except Exception as exc:
                issues.append(f"{seller} {query}: {exc}")
                break
    return list(rows.values()), issues
