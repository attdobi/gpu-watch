"""Exact US Radeon listings, with no network access."""
import json
from unittest import TestCase

from gpuwatch import amd

SUFFIX = "asrock-amd-radeon-ai-pro-r9700-graphic-card/r9700-ct-32g"


def page(suffix=SUFFIX, *, name=None, sku=None, label="In Stock &amp; Ready to Ship", **overrides):
    model, size = amd.CARDS[suffix][1:]
    url = amd.TECH_ROOT + suffix
    part = sku or suffix.split("/")[-1].upper()
    offer = dict({"@type": "Offer", "price": "2042", "priceCurrency": "USD", "url": url,
                  "availability": "https://schema.org/InStock",
                  "itemCondition": "https://schema.org/NewCondition"}, **overrides)
    product = {"@type": "Product", "name": name or f"Radeon {model} {size} GB GDDR6",
               "url": url, "sku": part, "mpn": part, "offers": offer}
    return (f'<script type="application/ld+json">{json.dumps(product)}</script>'
            f'<meta itemprop="price" content="2042"/><p class="ItemNav-InStock">{label}</p>')


class Radeon(TestCase):
    def test_catalog_and_fulfillment(self):
        rows, issues = amd.scan(lambda url: page(url.removeprefix(amd.TECH_ROOT)))
        self.assertFalse(issues)
        self.assertEqual(len(rows), len(amd.CARDS))
        self.assertTrue(all(r["in_stock"] and not r["delivery"] for r in rows))
        row = amd._row(page(sku="R9700 CT 32G"), SUFFIX)
        self.assertEqual(row["price"], 2042)
        self.assertIn("AMD Radeon AI PRO R9700 32GB", row["title"])

    def test_wrong_product_or_offer(self):
        for field in (dict(sku="OTHER"), dict(name="Radeon AI PRO R9700 48GB"),
                      dict(name="Radeon AI PRO R9700S 32GB"), dict(priceCurrency="CAD"),
                      dict(price="1"), dict(itemCondition="https://schema.org/UsedCondition"),
                      dict(url="https://other.example/")):
            with self.subTest(field=field), self.assertRaises(ValueError):
                amd._row(page(**field), SUFFIX)

    def test_uncertain_stock_and_partial_failure(self):
        self.assertFalse(amd._row(page(label="Out Of Stock"), SUFFIX)["stock_known"])
        sold = amd._row(page(availability="https://schema.org/OutOfStock", label="Out Of Stock"), SUFFIX)
        self.assertTrue(sold["stock_known"])
        self.assertFalse(sold["in_stock"])
        results, issues = amd.scan(lambda url: page() if url.endswith(SUFFIX) else "")
        self.assertEqual(len(results), 1)
        self.assertEqual(len(issues), len(amd.CARDS) - 1)
