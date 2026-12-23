"""Tracker prices are observations and cannot change alert state."""
from datetime import date, datetime, timezone
import json
import unittest
from unittest.mock import Mock

from gpuwatch import bestbuy, stockmaid


def page(key, checked="2026-12-23", **override):
    sku, title = bestbuy._PRODUCTS[key]
    offer = {"@type": "Offer", "price": "1999.99", "priceCurrency": "USD",
             "availability": "https://schema.org/OutOfStock", "seller": {"name": "Best Buy"}}
    offer.update(override)
    product = {"@type": "Product", "sku": sku, "name": title, "offers": offer}
    return (f"<p>Best Buy SKU {sku} &middot; Graphics Cards &middot; last checked {checked}</p>"
            '<script type="application/ld+json">' + json.dumps([product]) + '</script>')


class StockMaidTests(unittest.TestCase):
    def test_only_exact_best_buy_offer_in_multistore_result(self):
        doc = page("PNY 5090")
        header, data = doc.split('json">')
        product, = json.loads(data.split("</script>")[0])
        offer = product["offers"]
        other = dict(offer, price="4399.99", seller={"name": "Micro Center"})
        product["offers"] = [other, offer]
        result = stockmaid._row(header + 'json">' + json.dumps([product]) + "</script>",
                                "PNY 5090", date(2026, 12, 23))
        self.assertEqual(result["price"], 1999.99)
        self.assertTrue(result["sold_out"])
        product["offers"] = [offer, offer]
        with self.assertRaises(ValueError):
            stockmaid._row(header + 'json">' + json.dumps([product]) + "</script>",
                           "PNY 5090", date(2026, 12, 23))

    def test_two_quotes_without_stock_or_fulfillment(self):
        today = datetime.now(timezone.utc).date().isoformat()
        pages = {
            "https://stockmaid.com/skus/6614151": page("RTX 5090", today),
            "https://stockmaid.com/skus/6617116": page("PNY 5090", today, availability="InStock"),
        }
        rows, issues = stockmaid.scan(pages.__getitem__)
        self.assertEqual(issues, [])
        self.assertEqual([r["sold_out"] for r in rows], [True, False])
        for key, row in zip(stockmaid.KEYS, rows):
            self.assertEqual(row["price"], 1999.99)
            self.assertEqual(row["observed"], today)
            self.assertEqual(row["quote_source"], "StockMaid")
            self.assertEqual(row["url"], bestbuy.URLS[key])
            self.assertEqual(row["seller"], "Best Buy")
            self.assertFalse(row["stock_known"] or row["in_stock"] or row["condition"] or row["delivery"])

    def test_only_today_or_yesterday_utc(self):
        today = date(2026, 12, 24)
        self.assertTrue(stockmaid._row(page("RTX 5090"), "RTX 5090", today)["sold_out"])
        for checked in ("2026-12-22", "2026-12-25", "2026-12-32", ""):
            with self.assertRaises(ValueError):
                stockmaid._row(page("RTX 5090", checked), "RTX 5090", today)

    def test_reject_mismatched_price_source_or_identity(self):
        for markup in (page("PNY 5090"), page("RTX 5090", seller={"name": "Other"}),
                       page("RTX 5090", priceCurrency="CAD"), page("RTX 5090", price="NaN"),
                       page("RTX 5090").replace("Best Buy SKU", "Another Store SKU")):
            with self.assertRaises(ValueError):
                stockmaid._row(markup, "RTX 5090", date(2026, 12, 23))

    def test_stop_on_denial_or_timeout(self):
        for fetch in (Mock(side_effect=TimeoutError()), Mock(return_value="<title>Access denied</title>")):
            rows, issues = stockmaid.scan(fetch)
            self.assertEqual(rows, [])
            self.assertIn("StockMaid", issues[0])
            fetch.assert_called_once()
