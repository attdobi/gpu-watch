"""Dated, observation-only US Best Buy prices from StockMaid's public SKU pages."""
from datetime import date, datetime, timezone
import re

from . import bestbuy

# Only the two confirmed Best Buy SKUs. Link buyers directly to the retailer.
KEYS = ("RTX 5090", "PNY 5090")
BASE = "https://stockmaid.com/skus/"


def _row(page, key, today):
    sku, title = bestbuy._PRODUCTS[key]
    stamps = re.findall(
        rf'Best Buy SKU {sku}\s+(?:&middot;|·)\s+Graphics Cards\s+(?:&middot;|·)\s+'
        r'last checked (\d{4}-\d{2}-\d{2})\b', page)
    if len(stamps) != 1 or not 0 <= (today - date.fromisoformat(stamps[0])).days <= 1:
        raise ValueError("missing or outdated Best Buy check date")
    # The tracker publishes a Product/Offer block with the same SKU as Best Buy.
    row = bestbuy._row(page, key, require_bestbuy=True)
    if row["title"] != title:
        raise ValueError("unexpected seller")
    # Do not permit a tracker to start a new alert or reset one on a sellout.
    row.update(quote_source="StockMaid", observed=stamps[0], sold_out=row["stock_known"],
               stock_known=False, in_stock=False, condition="", delivery="")
    return row


def scan(fetch):
    rows, issues = [], []
    for key in KEYS:
        sku, _ = bestbuy._PRODUCTS[key]
        try:
            page = fetch(BASE + sku)
        except Exception as error:
            issues.append(f"Best Buy via StockMaid {sku}: {error}")
            if getattr(error, "code", None) == 404:
                continue
            break
        if re.search(r"<title[^>]*>[^<]*(?:access denied|captcha|robot check|verify you are human)", page, re.I):
            issues.append("Best Buy via StockMaid: verification required.")
            break
        try:
            rows.append(_row(page, key, datetime.now(timezone.utc).date()))
        except (ValueError, TypeError, AttributeError, OverflowError) as error:
            issues.append(f"Best Buy via StockMaid {sku}: {error}.")
    return rows, issues
