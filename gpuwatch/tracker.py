"""Recent third-party price observations. Never use these as inventory evidence."""
from datetime import datetime, timedelta
from html import unescape
import re
from urllib.parse import parse_qs, urlsplit
from zoneinfo import ZoneInfo

from .policy import model_for

BASE = "https://www.gpurestock.com/gpu/"
PAGES = {
    "rtx-5090": "RTX 5090",
    "rtx-pro-5000": "RTX PRO 5000",
    "rtx-pro-6000-blackwell": "RTX PRO 6000",
    "rtx-pro-6000-max-q": "RTX PRO 6000",
}
STORES = {
    "amazon.com": ("Amazon US (seller unverified)", r"/dp/[A-Z0-9]{10}/?"),
    "bhphotovideo.com": ("B&H", r"/c/product/\d+-REG/[\w.-]+\.html"),
    "newegg.com": ("Newegg", r"/(?:[\w.-]+/)?p/[A-Z0-9-]+"),
    "bestbuy.com": ("Best Buy", r"/(?:product|site)/[\w./-]+"),
}
EASTERN = ZoneInfo("America/New_York")
PACIFIC = ZoneInfo("America/Los_Angeles")


def _observed(text, now):
    match = re.search(r"\b([A-Z][a-z]{2} \d{1,2}, \d{1,2}:\d{2} [AP]M) ET$", text)
    if not match:
        return None
    for year in (now.year, now.year - 1):
        try:
            stamp = datetime.strptime(f"{year} {match[1]}", "%Y %b %d, %I:%M %p").replace(tzinfo=EASTERN)
        except ValueError:
            continue
        if timedelta() <= now - stamp <= timedelta(hours=24):
            return stamp.astimezone(PACIFIC).isoformat()


def _link(domain, url):
    parsed = urlsplit(unescape(url))
    if domain == "newegg.com" and parsed.netloc == "click.linksynergy.com":
        # Extract the product URL locally, never follow a tracking redirect.
        parsed = urlsplit(parse_qs(parsed.query).get("murl", [""])[0])
    if (parsed.scheme == "https" and parsed.netloc == "www." + domain
            and re.fullmatch(STORES[domain][1], parsed.path)):
        return parsed._replace(query="", fragment="").geturl()


def _text(cell):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", cell)).split())


def _parse(page, slug, now):
    for line in re.findall(r"<tr\b[^>]*>(.*?)</tr>", page, re.S | re.I):
        cells = re.findall(r"<td\b[^>]*>(.*?)</td>", line, re.S | re.I)
        if len(cells) != 6:
            continue
        price, _, availability, condition, domain, info = map(_text, cells)
        if domain not in STORES or condition != "New" or not re.fullmatch(r"\$[1-9]\d{0,2}(?:,\d{3})*\.\d{2}", price):
            continue
        anchor = re.search(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', cells[-1], re.S)
        observed = _observed(info, now)
        if not anchor or not observed:
            continue
        url = _link(domain, anchor[1])
        title = _text(anchor[2])
        if not url or not re.search(r"\b(?:graphics? card|GPU|GeForce)\b", title, re.I):
            continue
        # These desktop models have one capacity. Never infer the 48/72 GB 5000 variant.
        if not re.search(r"\b\d+\s*GB?\b", title, re.I):
            if slug == "rtx-5090" and re.search(r"\b5090\b", title):
                title += " 32GB"
            elif slug.startswith("rtx-pro-6000") and re.search(r"\b6000\b", title):
                title += " 96GB"
        if model_for(title) != PAGES[slug]:
            continue
        if availability.split(" · ")[0] not in ("In Stock", "Low Stock", "Out of Stock"):
            continue
        yield dict(seller=STORES[domain][0], title=title, price=float(price[1:].replace(",", "")),
                   url=url, observed=observed, quote_source="GPU Restock", in_stock=False,
                   stock_known=False, condition="", delivery="", sold_out=availability.startswith("Out of Stock"))


def scan(fetch):
    rows, issues = [], []
    for slug in PAGES:
        try:
            observed = list(_parse(fetch(BASE + slug), slug, datetime.now(EASTERN)))
            if not observed:
                issues.append(f"GPU Restock {slug}: no matching prices within 24 hours.")
            rows.extend(observed)
        except Exception as exc:
            issues.append(f"GPU Restock {slug}: {exc}")
            if isinstance(exc, OSError):
                break
    return rows, issues
