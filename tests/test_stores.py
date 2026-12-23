import json
import unittest

from gpuwatch import stores


TITLE = "NVIDIA RTX PRO 5000 Blackwell Workstation 48GB GDDR7"
URL = stores.CENTRAL + "/example.html"
INVENTORY = """
<ul>
<li><div class="Storetilte_centent_Name"><a href="#">Santa Clara</a></div>
    <div class="instock">0</div></li>
<li><div class="Storetilte_centent_Name"><a href="#">San Mateo</a></div>
    <div class="instock">1</div></li>
</ul>
Disclaimer: We can do transfers between stores or special order for your convenience.
"""
CARD = f"""
<li class="item product product-item">
<a class="product-item-link" href="{URL}">{TITLE}</a>
{INVENTORY}
<span data-price-amount="9000" data-price-type="oldPrice"></span>
<span data-price-amount="7999.99" data-price-type="finalPrice"></span>
<button>Add to Cart</button></li>
"""
DETAIL = f"""
<meta property="og:url" content="{URL}"/>
<meta property="product:availability" content="in stock"/>
<meta property="product:price:amount" content="7999.99"/>
<meta property="product:price:currency" content="USD"/>
{INVENTORY}
"""


class StoreTest(unittest.TestCase):
    def test_pickup_and_discount(self):
        row, card = next(stores._central_cards(CARD))
        stores._verify_central(row, card, lambda _: DETAIL, False)
        self.assertTrue(row["in_stock"])
        self.assertTrue(row["stock_known"])
        self.assertEqual(row["delivery"], "Pickup in San Mateo")
        self.assertEqual(row["price"], 7999.99)

    def test_cart_does_not_prove_stock(self):
        row, card = next(stores._central_cards(CARD))
        stores._verify_central(row, card + " Special Order", lambda _: self.fail(), True)
        self.assertFalse(row["in_stock"])
        self.assertFalse(row["stock_known"])
        stores._verify_central(row, card, lambda _: DETAIL.replace("in stock", "out of stock"), True)
        self.assertFalse(row["in_stock"])

    def test_shipping_requires_policy_and_metadata(self):
        row, card = next(stores._central_cards(CARD.replace(INVENTORY, "")))
        def fetch(_):
            return DETAIL.replace(INVENTORY, '"shippingDetails":{}')
        stores._verify_central(row, card, fetch, False)
        self.assertEqual(row["delivery"], "")
        stores._verify_central(row, card, fetch, True)
        self.assertIn("US shipping", row["delivery"])

    def test_price_mismatch(self):
        row, card = next(stores._central_cards(CARD))
        with self.assertRaises(ValueError):
            stores._verify_central(row, card, lambda _: DETAIL.replace("7999.99", "8899.99"), True)
        self.assertFalse(row["in_stock"])

    def test_exclusions_and_boundaries(self):
        for suffix in [" Server", " Notebook", " Open Box", " Bundle", " Software Kit"]:
            self.assertEqual(list(stores._central_cards(CARD.replace(TITLE, TITLE + suffix))), [])
        self.assertEqual(list(stores._central_cards(CARD.replace(URL, "https://example.org/a"))), [])

    def test_store_match(self):
        base = stores.SEARCHES["Micro Center"]
        def parse(city):
            data = {"@type": "Product", "name": TITLE, "url": "/product/1", "offers": {
                "@type": "Offer", "itemCondition": "https://schema.org/NewCondition",
                "priceCurrency": "USD", "price": 8500, "availability": "https://schema.org/InStock",
                "availableAtOrFrom": {"name": city}}}
            page = f'<script type="application/ld+json">{json.dumps(data)}</script>'
            return next(stores._structured(page, "Micro Center", base))
        self.assertEqual(parse("Santa Clara Store")["delivery"], "Santa Clara pickup")
        self.assertEqual(parse("Denver Store")["delivery"], "")

    def test_source_failure_does_not_hide_results(self):
        def fetch(url):
            if url == URL:
                return DETAIL
            if "catalogsearch" in url:
                return CARD
            raise OSError("denied")
        rows, issues = stores.scan(fetch)
        self.assertEqual(len(rows), 1)
        self.assertTrue(rows[0]["in_stock"])
        self.assertEqual(len(issues), 3)
