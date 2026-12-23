import json
import unittest

from gpuwatch import nvidia


ASUS_URL = "https://eshop.asus.com/us/card.html"
ASUS_TITLE = "GeForce RTX™ 5090 32GB GDDR7"
TECH_URL = nvidia.TECH_ROOT + next(k for k in nvidia.PRO if k.endswith("5000b-pb"))


def page(url=TECH_URL, title="PNY RTX Blackwell PRO 5000 48 GB GDDR7", **changes):
    offer = {"@type": "Offer", "url": url, "priceCurrency": "USD",
             "availability": "https://schema.org/InStock", "price": "8400",
             "itemCondition": "https://schema.org/NewCondition",
             "shippingDetails": {"shippingDestination": {"addressCountry": "US"}}}
    offer.update(changes)
    product = {"@type": "Product", "sku": "VCNRTXPRO5000B-PB", "name": title, "offers": offer}
    return ('<script type="application/ld+json">' + json.dumps(product) + '</script>'
            '<p class="ItemNav-InStock stock">In Stock &amp; Ready to Ship</p>')


class NvidiaTests(unittest.TestCase):
    def test_pro_requires_both_stock_signals(self):
        row = nvidia._row(page(), TECH_URL, nvidia.TECH)
        self.assertTrue(row["in_stock"])
        self.assertEqual(row["price"], 8400.0)
        self.assertIn("Confirm ZIP", row["delivery"])
        with self.assertRaises(ValueError):
            nvidia._row(page().replace("In Stock", "Out of Stock"), TECH_URL, nvidia.TECH)
        row = nvidia._row(page(availability="OutOfStock"), TECH_URL, nvidia.TECH)
        self.assertFalse(row["in_stock"])
        self.assertFalse(row["delivery"])

    def test_reject_wrong_product_or_currency(self):
        for doc in (page(priceCurrency="CAD"), page(title="RTX PRO 5000 Server 48 GB GDDR7"),
                    page(title="RTX PRO 5000 72GB GDDR7"), page(price="NaN")):
            with self.assertRaises(ValueError):
                nvidia._row(doc, TECH_URL, nvidia.TECH)

    def test_asus_does_not_promote_laptops_or_unverified_shipping(self):
        link = f'<a class="product-item-link" href="{ASUS_URL}">{ASUS_TITLE}</a>'
        laptop = link.replace("card.html", "laptop.html").replace("GeForce", "Laptop GeForce")
        self.assertEqual(nvidia._asus_urls(link + laptop + link), [ASUS_URL])
        row = nvidia._row(page(ASUS_URL, ASUS_TITLE), ASUS_URL, nvidia.ASUS)
        self.assertEqual(row["title"], "GeForce RTX 5090 32GB GDDR7")
        self.assertEqual(row["delivery"], "")

    def test_failure_isolated(self):
        rows, issues = nvidia.scan({TECH_URL: page()}.__getitem__)
        self.assertEqual(len(rows), 1)
        self.assertIn("ASUS", issues[0])
        self.assertEqual(len(issues), len(nvidia.PRO))
