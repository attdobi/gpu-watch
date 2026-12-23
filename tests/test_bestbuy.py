"""Public Best Buy SKU checks. Fixtures never query the live site."""
import json
import unittest
from unittest.mock import Mock

from gpuwatch import bestbuy


def page(sku=6614151, name="NVIDIA GeForce RTX 5090 Founders Edition 32 GB", **changes):
    offer = {"@type": "Offer", "priceCurrency": "USD", "price": "1999.99",
             "availability": "https://schema.org/InStock"}
    offer.update(changes)
    product = {"@type": "Product", "sku": sku, "name": name, "offers": offer}
    return '<script type="application/ld+json">' + json.dumps(product) + '</script>'


class BestBuyTests(unittest.TestCase):
    def test_unverified_until_delivery_proven(self):
        rows, _ = bestbuy.scan(lambda url: page() + "<span>$83.34/mo</span>")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["price"], 1999.99)
        self.assertFalse(rows[0]["stock_known"] or rows[0]["delivery"])
        row = bestbuy._row(page(availability="https://schema.org/OutOfStock"), "RTX 5090")
        self.assertTrue(row["stock_known"])
        self.assertFalse(row["in_stock"])

    def test_marketplace_and_product_identity(self):
        markup = page("12597118", "XFX Radeon AI PRO R9700 32GB", seller={"name": "Third party"})
        item = bestbuy._row(markup, "R9700")
        self.assertIn("Marketplace", item["title"])
        self.assertEqual(item["seller"], "Best Buy")
        for key, (sku, title) in bestbuy._PRODUCTS.items():
            self.assertEqual(bestbuy._row(page(sku, title), key)["url"], bestbuy.URLS[key])

    def test_reject_ambiguous_or_wrong_listing(self):
        for markup in (page(1), page(name="RTX 5090 16GB"), page(name="Open-box RTX 5090 32GB"),
                       page(price="NaN"), page(priceCurrency="CAD"), page(itemCondition="UsedCondition"),
                       page() + page(price=7000), page(**{"@type": "AggregateOffer"})):
            with self.assertRaises(ValueError):
                bestbuy._row(markup, "RTX 5090")

    def test_stop_after_denial_and_do_not_mix_in_dated_rows(self):
        for fetch in (Mock(side_effect=TimeoutError()), Mock(return_value="<title>Access denied</title>")):
            rows, issues = bestbuy.scan(fetch)
            self.assertEqual(rows, [])
            self.assertTrue(issues[0].startswith("Best Buy"))
            fetch.assert_called_once()
